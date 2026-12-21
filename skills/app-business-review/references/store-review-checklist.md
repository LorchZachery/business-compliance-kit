# App Store and Google Play: rejection risks and launch process

Last verified: 2026-12. Guidelines change several times a year. Cite the guideline number and
check the current text before stating it:
- Apple App Review Guidelines: https://developer.apple.com/app-store/review/guidelines/
- Google Play policy center: https://play.google.com/about/developer-content-policy/

## iOS: what gets apps rejected (detectable from code)

**Permissions and privacy**
- Every permission has an Info.plist usage string that says *what for* ("We use the camera so you can scan trail receipts"), not "Needs camera" (5.1.1). Expo: `ios.infoPlist` and plugin options in app.json. Xcode 13+ projects often have no Info.plist: look for `INFOPLIST_KEY_NS...UsageDescription` in project.pbxproj.
- Ask for permission at the moment it is needed, and keep working if the user says no.
- Tracking: ATT prompt before any tracking; label and manifest say so (5.1.2, see privacy-and-store-labels.md).
- PrivacyInfo.xcprivacy declares every required-reason API (upload is rejected otherwise).
- **Third-party AI** (5.1.2(i), updated Nov 2025): disclose and get the user's permission *before* sending personal data to a third-party AI service. Put a consent step in the app, not only a policy line.
- Privacy policy link in App Store Connect *and* inside the app (5.1.1(i)).

**Accounts**
- Apps that let people create an account must let them **delete the account from inside the app** (5.1.1(v)), not just "email us". Deletion must delete the account and its data (keep only what law requires, and say so). Sign in with Apple users: revoke the token on deletion.
- Don't force sign-up for features that don't need an account (5.1.1(v)).
- Login Services (4.8): if you offer third-party or social login (Google, Facebook...), also offer an equivalent privacy-focused login (Sign in with Apple qualifies). Check the current exceptions.

**Payments**
- Digital goods, features and subscriptions used in the app must use In-App Purchase (3.1.1), except where a storefront rule allows a link-out (US storefront rules changed after Epic v. Apple; check the current text). Physical goods and real-world services use other payment methods (3.1.3(e) and related).
- Subscription screens (3.1.2) show: what you get, price, billing period, that it auto-renews, how to cancel, a **Restore Purchases** button, and working links to Terms of Use (EULA) and Privacy Policy. Put the same links in the App Store description or EULA field.
- Free trials: state what it converts to and when.
- Before any IAP can be tested or sold: Paid Apps Agreement signed and tax and banking done in App Store Connect (business-setup.md).

**Content and functionality**
- 2.1 Completeness: no crashes, placeholder text ("lorem ipsum"), broken links, empty screens, or "coming soon" features. Backend must be live during review.
- 4.2 Minimum functionality: thin website wrappers get rejected; show native value.
- 4.3 Spam: template clones and many near-identical apps.
- 1.2 User-generated content (chat, posts, profiles, photos): a way to filter objectionable content, **report** content and users, **block** abusive users, act on reports quickly (Apple's UGC rejection notes commonly ask for action within 24 hours), and published contact info. Terms must forbid objectionable content. Social/dating apps also need age gating appropriate to the content.
- Generative AI output: content filtering, reporting, and an age rating that matches the worst likely output.
- 1.4.1 / 5.1.3 Health: medical claims need evidence; health and fitness data may not be used for advertising or data mining, and personal health information may not be stored in iCloud. Read the current text when the app touches health.
- Kids Category (1.3) and apps for kids: no third-party analytics/ads that send data, parental gates.

**App Store Connect answers**
- Age rating questionnaire: Apple moved to 4+, 9+, 13+, 16+, 18+ and required answers to the new questions by January 31, 2026; new content descriptors were announced for November 2026 (verify current state in App Store Connect). Answer truthfully for chat, UGC, dating, AI, gambling-like mechanics.
- EU Digital Services Act **trader status**: every developer must declare it; apps without it were removed from the EU storefront starting February 17, 2025. Traders have their address, phone and email shown on the product page: use business contact details, not your home.
- Export compliance: set `ITSAppUsesNonExemptEncryption` = NO in Info.plist (Expo: `ios.config.usesNonExemptEncryption: false`) if you only use HTTPS/standard OS crypto; otherwise you answer the question on every build.
- Metadata (2.3): screenshots show the real app; no other platform's names or devices; no "beta"/"test" wording; no prices in the name.

## iOS: review process gotchas

- **Reviewer access** (2.1): give a working demo account (with sample content already in it) and step-by-step review notes in App Store Connect. If login is phone/OTP only, give a reviewer number and code that work any time *only for that account*, and say so in the notes. Explain any hardware, location or invite requirement.
- **Information requests** (2.1): Apple often asks for a screen recording of a flow (account deletion, purchase, report/block, permission prompts). Record it on a real device and attach it in the reply.
- **Seed and test data**: remove fake users, test posts, test phone numbers and fixed OTP codes (Supabase `[auth.sms.test_otp]`, Firebase test phone numbers) before public launch, except the reviewer account. Fake profiles in a social app read as deceptive.
- Resolution Center replies: short, polite, point to the exact change and where to find it. Template:

  > Thank you for the review. We have [change], available in build [x]. To see it: [steps]. Demo account: [user] / password in the review notes. [Screen recording attached.] Please let us know if anything else is needed.

## Android (Google Play)

**Technical**
- Target API level: new apps and updates must target Android 16 (API 36) from August 31, 2026 (verify the current year's rule: https://developer.android.com/google/play/requirements/target-sdk).
- Restricted permissions need a declaration and a core use case, otherwise rejection: `ACCESS_BACKGROUND_LOCATION` (declaration + video), `QUERY_ALL_PACKAGES`, `MANAGE_EXTERNAL_STORAGE`, SMS and Call Log, `REQUEST_INSTALL_PACKAGES`, accessibility services, `USE_FULL_SCREEN_INTENT` (calling/alarm apps), exact alarms.
- Photo and Video Permissions policy: `READ_MEDIA_IMAGES` / `READ_MEDIA_VIDEO` only if broad media access is core; otherwise use the system photo picker and remove them.
- Foreground services (Android 14+): declare each service type in Play Console, often with a video.
- Advertising ID declaration matches whether `AD_ID` is used.
- Cleartext traffic off (`usesCleartextTraffic` false or a network security config).

**Play Console declarations (App content)**
- Privacy policy URL; Data safety form (privacy-and-store-labels.md); **App access** with working reviewer credentials in English that never expire (Google's requirement); Ads declaration; Content rating (IARC questionnaire); Target audience and content (under-13 = Families policy); news, health, financial features, government declarations when relevant.
- **Account deletion**: if the app lets users create an account, offer deletion in the app *and* a web page where users can request deletion without reinstalling; put that URL in the Data safety form. The page must name the app or developer and explain what is deleted and kept.
- **Child Safety Standards** policy: apps in the Social or Dating categories must publish externally visible standards prohibiting child sexual abuse and exploitation (CSAE), provide an in-app way to report concerns, act on reports and comply with child safety laws, and name a CSAM point of contact in Play Console.
- Billing: digital goods through Google Play Billing (or an approved alternative billing program where available). A Google payments profile / merchant account is needed before paid apps or in-app products.

**New personal developer accounts: closed testing before production**
- Personal accounts created after November 13, 2023 must run a **closed test with at least 12 testers opted in for at least 14 consecutive days** before they can apply for production access (verified 2026-12: https://support.google.com/googleplay/android-developer/answer/14151465). Open testing does not count. Budget about three weeks.
- Organization accounts (needs a D-U-N-S number) are not subject to this requirement. See business-setup.md.
- Google also asks questions about the test when you apply; keep notes of feedback and fixes.

## Both stores: launch-day checklist

- [ ] Reviewer demo account works, has content, documented in review notes / App access
- [ ] Seed data, fake users, test OTP numbers removed (reviewer account excepted)
- [ ] Privacy policy, terms, account deletion page, support page live on your domain, with the legal entity name
- [ ] Store privacy answers match the inventory (privacy_sync.py)
- [ ] Subscription screen has price, period, auto-renew, cancel, restore, Terms and Privacy links
- [ ] Report/block/moderation working for any user content
- [ ] Age rating answers match content (chat, UGC, AI, dating)
- [ ] Screenshots from the current build
- [ ] Crash-free on the oldest supported OS version
- [ ] Support email answered (stores and users will write)
