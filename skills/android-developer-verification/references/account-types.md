# Account types: Android Developer Console vs Play Console

Last verified: 2026-12-17. Sources are listed per section; see `rules-and-timeline.md` for the full list.

## Which console

| If you distribute... | Use | Why |
|---|---|---|
| Only on Google Play | **Play Console** (your existing account) | Identity already verified for most developers; Play registered over 99% of Play apps automatically. |
| On Google Play and elsewhere (website, F-Droid, other stores) | **Play Console** | It has an Android developer verification page where you register outside-Play package names and extra keys. You do not need a second console. |
| Only outside Google Play | **Android Developer Console** (android.google.com/developerconsole) | The new console for developers with no Play account. |

Source: [guides](https://developer.android.com/developer-verification/guides), [Play Console guide](https://developer.android.com/developer-verification/guides/google-play-console), Play Console PDF guide (March 2026).

"Android developer console vs Play console" in one line: Play Console is for anyone with apps on Google Play and handles verification for their outside-Play apps too; the Android Developer Console is only for developers who never publish on Play.

## Android Developer Console account types

| | Full distribution: individual | Full distribution: organization | Limited distribution |
|---|---|---|---|
| For | Professional or commercial developers | Companies, nonprofits, government | Students, hobbyists, learners, personal use; "no commercial intent" |
| Installs | Unlimited apps and installs, any channel | Same | Up to **50 devices** whose users accepted your invitation |
| Fee | **$25** | **$25** | **Free** |
| Identity | Government-issued photo ID and proof of address; private email and phone verified by one-time password | **D-U-N-S number**, website verified in **Google Search Console**, official organization documents, email and phone | Google Account with 2-Step Verification, a Google payments profile (legal name and address), a contact email. **No government ID** |
| Time | About 10 minutes with documents ready; a new D-U-N-S number can take up to 28 days | | |

Sources:

- [Full distribution](https://developer.android.com/developer-verification/guides/full-distribution) (undated): documents, "about 10 minutes", unlimited apps and installs.
- [Limited distribution](https://developer.android.com/developer-verification/guides/limited-distribution) (undated): free, 50 devices, sign-up requirements, invitation by QR code or link.
- [FAQ](https://developer.android.com/developer-verification/guides/faq): $25 fee for full distribution, waived for limited (entry updated 2026-03-25); 50 devices without ID (entry updated 2026-11-30); D-U-N-S takes up to 28 days (entry updated 2025-09-03); limited can be upgraded to full but not the reverse (entry updated 2026-06-08).
- [2026-11-19 post](https://developer.android.com/blog/posts/android-developer-verification-2027): the limit was raised "from 20 to 50 authorized devices". Older pages and posts (2026-03-19, 2026-03-30, 2026-06-18) still say 20.

Unverified:

- Whether the $25 Android Developer Console fee is one-time or recurring **(unverified)**. Google compares it to Play's $25 registration fee, which is one-time, but does not say so for the new console.
- Which payment methods are accepted per country **(unverified)**; the FAQ says Google is "actively working to support multiple forms of payment".
- Exactly which identity documents are accepted outside the US **(unverified)**; Google says they "vary based on" location.

## Choosing

1. On Google Play at all: Play Console. Stop here.
2. Outside Play only, and the app goes to the public (a website, GitHub releases, F-Droid, another store): **full distribution**. Choose organization if you publish as a company (you need a D-U-N-S number and a verified website); otherwise individual.
3. Outside Play only, and the app goes to 50 or fewer known devices (family, classmates, a club), with no commercial intent: **limited distribution**. Each user accepts your invitation on their device.
4. Prefer not to verify at all: users can install your unregistered app after enabling the **advanced flow** (see `sideloading-and-alt-stores.md`). Expect friction: a one-day wait and a warning on every install.

## Play Console developers

- "For most Play developers, no new action is required for identity verification." Confirm under Developer account > Settings. Source: [Play Console guide](https://developer.android.com/developer-verification/guides/google-play-console).
- Apps Play could not register automatically include suspended apps and apps whose known key is not eligible (for example when a different key has more installs outside Play). Source: Play Console PDF guide (March 2026).
- New apps created in Play Console are registered when created. If the package name was already used outside Play, you must prove ownership of the key that signed it. Source: same PDF.

## Questions to ask the developer

- Do you publish on Google Play? Under which account (individual or organization)?
- Where else do users get the app?
- Roughly how many devices? Any commercial use?
- Do you have a D-U-N-S number and a website you can verify in Search Console (organizations)?
