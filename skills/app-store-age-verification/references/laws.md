# US app store and OS age-assurance laws: developer duties

Last verified: 2026-12-17. Not legal advice.

These laws are in active litigation and keep being amended. **Before advising, search the web for each law that applies** (for example "Texas SB 2420 Fifth Circuit ruling", "Utah app store accountability act effective date") and tell the user what changed since this date. Prefer primary sources: legislature sites, court opinions, attorney general releases, Apple Developer News, Google Play Console Help.

`scripts/laws.json` holds the same data for `scripts/applicability.py`. Update both together.

There are two models:

- **App store model** (Texas, Utah, Louisiana, Alabama). The app store verifies age and gets parental consent. The developer must use that store data, tell the stores about significant changes, and limit how it uses the data.
- **OS signal model** (California, Colorado). The operating system asks for age at device or account setup and sends an age bracket. The developer must request the signal and treat it as the primary indicator of age.

All of them use the same four brackets: under 13, 13-15, 16-17, 18+.

## Summary

| Law | id | Model | Effective | Status on 2026-12-17 |
|---|---|---|---|---|
| Texas SB 2420 | `tx-sb2420` | App store | 2026-01-01 | **Enforceable.** The injunction was stayed on 2026-06-04 and the appeal is pending. |
| Utah SB 142, amended by HB 498 | `ut-sb142` | App store | 2027-05-06 | Not yet in effect. |
| Louisiana HB 570, replaced by HB 977 (Act 185) | `la-hb570` | App store | 2027-07-01 | Not yet in effect. |
| Alabama HB 161 (Act 2026-59) | `al-hb161` | App store | 2027-01-01 | Litigation stayed. The AG agreed not to enforce until his rules take effect, estimated July 2027 at the earliest. |
| California AB 1043, amended by AB 1856 | `ca-ab1043` | OS signal | 2027-01-01 | Starts in two weeks. |
| Colorado SB26-051 | `co-sb26-051` | OS signal | 2028-07-01 | Not yet in effect. |

## Texas SB 2420, App Store Accountability Act (`tx-sb2420`)

- **Citation:** Tex. Bus. & Com. Code ch. 121. Signed 2025-05-27. Statutory effective date 2026-01-01.
- **Who is covered:** app stores and the developers of apps they distribute to Texas users.
- **Developer duties:**
  - **Age rating.** Give the app and each in-app purchase an age rating, and give each store both the rating and the content that led to it (sec. 121.052).
  - **Significant changes.** Notify each store *before* a significant change to the terms of service or privacy policy (sec. 121.053). The statute counts two kinds of change as significant: a change to the types of personal data collected, stored or shared, and a material change to functionality or user experience. Apple also treats an age-rating change as significant for Texas. Minors need parental consent before they can use the changed app.
  - **Verification.** Build a system that uses the store's data to verify age category and, for minors, parental consent (sec. 121.054).
  - **Use and deletion.** Use the data only to enforce age restrictions, comply with law, and set safety defaults. Delete the personal data the store provided once verification is complete (sec. 121.055). Ask counsel how long you may keep the derived bracket.
  - **Violations.** It is a violation to share or disclose the age data, to knowingly misrepresent a rating, or to enforce terms of service against a minor who agreed without consent (sec. 121.056).
- **Enforcement:** a violation is a deceptive trade practice under the Texas DTPA (sec. 121.101). Sources disagree on whether private plaintiffs can sue. There is a good-faith safe harbor for relying on store data and widely used rating standards.
- **Litigation:** *SEAT v. Paxton* and *CCIA v. Paxton* (W.D. Tex.; 5th Cir. Nos. 25-51073 and 26-50001).
  1. 2025-12-23: the district court issued a preliminary injunction.
  2. 2026-05-28: the Fifth Circuit issued an administrative stay.
  3. 2026-06-04: the Fifth Circuit granted a stay pending appeal in a published opinion.
  4. 2026-07-06: the Supreme Court denied vacatur.
  5. 2026-08-04: oral argument.
  6. No merits ruling was found as of 2026-11-19. **Check for one.**
- **What the stores do:**
  - Apple applies the law to new Texas Apple Accounts from 2026-06-04. Accounts on iOS 18 or earlier are not affected.
  - Google Play returns verified signals for eligible Texas users. It started with accounts created after 2026-05-28.
- **Sources:**
  - [Enrolled text](https://capitol.texas.gov/tlodocs/89R/billtext/html/SB02420F.htm) (2025)
  - [5th Cir. opinion](https://law.justia.com/cases/federal/appellate-courts/ca5/25-51073/25-51073-2026-06-04.html) (2026-06-04)
  - [SCOTUSblog](https://www.scotusblog.com/2026/07/supreme-court-allows-texas-to-enforce-law-requiring-age-verification-and-parental-consent-on-app/) (2026-07-06)
  - [CCIA](https://ccianet.org/news/2026/08/ccia-presents-arguments-why-texas-app-store-law-likely-violates-first-amendment/) (2026-08-03)
  - [Apple Developer News](https://developer.apple.com/news/?id=sg176nne) (2026-06-03)
  - [Google regional protections](https://developer.android.com/distribute/age-appropriate-experiences/regional-protections) (updated 2026-12-15)
- **Last verified:** 2026-12-17

## Utah SB 142, App Store Accountability Act, amended by HB 498 (`ut-sb142`)

- **Citation:** Utah Code 13-76-101 et seq. HB 498 was signed 2026-03-18.
- **Effective:** 2027-05-06, for both store and developer duties and the private right of action. HB 498 moved the date. Existing accounts must be verified within 12 months.
- **Developer duties (13-76-202):**
  - **When to verify.** Verify age category and consent through the store at download, at purchase, at first launch of a pre-installed app, and on a significant change.
  - **How often to re-ask.** Do not prompt the user to re-verify more than once every 12 months. The exceptions are suspected account transfer or misuse, and new-account creation. The platform call on each launch returns the cached answer without a new prompt; confirm with counsel that it is not a re-request.
  - **Conflicting data.** If the store's data and your own disagree, use the lower age category for defaults.
  - **Significant changes.** Notify the stores. Here a significant change is any of these:
    - a material change to the terms or privacy policy that changes data categories;
    - a change to the rating or content descriptors;
    - newly added in-app purchases or ads.
  - **Data use.** Use the data only for age limits, compliance and safety, and never share it.
  - **Terms of service.** Do not enforce them against a minor who lacks verified consent.
  - **Blocking minors.** You may ask stores to block minors from downloading the app.
- **Enforcement:** a harmed minor or parent can sue for the greater of actual damages or $1,000 per violation, plus fees (13-76-401). The enrolled text allows suits against developers for some violations, though one law-firm summary says developers are not exposed. There is a safe harbor for good-faith reliance on store data if the developer also complied (13-76-402).
- **Litigation:** CCIA sued on 2026-02-05 and voluntarily dismissed on 2026-04-21.
- **Note:** Apple's 2026-02-24 post said Utah flows would apply to new accounts from 2026-05-06. That was before HB 498. Check Apple's current behavior.
- **Sources:**
  - [HB 498 enrolled](https://le.utah.gov/Session/2026/bills/enrolled/HB0498.pdf) (2026-03)
  - [Squire Patton Boggs](https://www.privacyworld.blog/2026/11/app-store-age-verification-laws-your-questions-answered-updated/) (2026-11-19)
  - [Apple Developer News](https://developer.apple.com/news?id=f5zj08ey) (2026-02-24)
- **Last verified:** 2026-12-17

## Louisiana app store act: HB 570 (2025), replaced by HB 977 / Act 185 (2026) (`la-hb570`)

- **Citation:** La. R.S. 51:1771 et seq. The section numbers after Act 185 are not verified.
- **Effective:** 2027-07-01. HB 570 (Act 481) was due on 2026-07-01 but never took effect. Act 185 (signed 2026-05-15) repealed and re-enacted it.
- **Developer duties:**
  - **Using the signals.** You may rely on the store's age and consent signals. If your own data conflicts, the store signal controls unless you *know* your data is more accurate. In that case, use your data or the lower age.
  - **Data.** Do not sell age data.
  - **Significant changes.** Notify the stores.
  - **Family accounts.** The act adds a "family account" option.
- **Enforcement:** the Attorney General only, up to $10,000 per violation, after a 45-day cure period. There is no private right of action.
- **Litigation:** none reported.
- **Sources:**
  - [Alston & Bird](https://www.alstonprivacy.com/louisiana-delays-app-store-accountability-effective-date-to-july-2027/) (2026-05-27)
  - [Louisiana Legislature, HB 570](https://www.legis.la.gov/Legis/BillInfo.aspx?i=248616) (2025)
- **Last verified:** 2026-12-17

## Alabama HB 161 / Act 2026-59, App Store Accountability Act (`al-hb161`)

- **Citation:** Act 2026-59, signed 2026-02-17 (some outlets report other dates). The Code of Alabama section is not verified.
- **Effective:** 2027-01-01 by statute. Accounts that existed on 2026-10-02 must be verified by 2027-10-01.
- **Developer duties:**
  - **When to verify.** Verify age category and consent through the store at download, at purchase, at first launch, and on a significant change.
  - **Conflicting data.** Use the lowest age category.
  - **How often to re-ask.** Do not prompt the user to re-verify more than once every 12 months. The cached platform call on each launch does not re-prompt; confirm with counsel.
  - **Significant changes.** Notify the stores of changes to data, rating or monetization.
  - **Data.** Do not share age data.
- **Enforcement:** the Attorney General only, for knowing or reckless violations, up to $7,500 per violation. There is a good-faith safe harbor for developers.
- **Litigation:** *CCIA v. Marshall*, M.D. Ala. No. 2:26-cv-00897, filed 2026-10-28.
  - The case was stayed on 2026-11-20 after the AG committed not to enforce until his age-verification rules take effect, estimated July 2027 at the earliest.
  - The AG's request for information closes on 2027-01-08.
  - Google says Alabama signals start after the AG's rules.
- **Sources:**
  - [Hunton](https://www.hunton.com/privacy-and-cybersecurity-law-blog/alabama-enacts-app-store-accountability-act-requiring-age-verification) (2026-03-09)
  - [Alabama Daily News](https://aldailynews.com/judge-grants-stay-in-app-store-age-verification-lawsuit-as-marshall-seeks-public-input-on-developing-rules/) (2026-12-05)
  - [Ashurst Perkins Coie](https://www.ashurstperkinscoie.com/en/insights/new-state-rules-for-games-and-apps-take-effect-january-1/) (2026-12-02)
- **Last verified:** 2026-12-17

## California AB 1043, Digital Age Assurance Act, amended by AB 1856 (`ca-ab1043`)

- **Citation:** Cal. Civ. Code 1798.500 et seq. (Stats. 2025, ch. 675). Signed 2025-10-13.
- **Effective:** operative 2027-01-01. Devices and apps that predate it must comply by 2027-07-01. One source limits the app part to apps last updated on or after 2026-01-01.
- **Who is covered:** operating-system providers, app stores and developers.
  - The OS asks for age or birth date at account setup. This is self-declared; there is no ID check.
  - The OS sends a bracket signal.
- **Developer duties (1798.501):**
  - **When to ask.** Request the signal when the app is **downloaded and launched**.
  - **Knowledge.** Receiving the signal counts as actual knowledge of the user's age across all your platforms and access points.
  - **Primary indicator.** Treat the signal as the primary indicator of age unless you have internal **clear and convincing** information otherwise. Do not willfully disregard that information.
  - **Data.** Request the minimum data needed, and do not share the signal for unrelated purposes.
  - There is no parental-consent step in this law.
- **AB 1856** (signed 2026-09-10):
  - Exempts operating systems and app distributors whose license lets recipients copy, modify and redistribute (the open-source exemption).
  - Requires app stores to pass the signal to developers.
  - Treats age that an account holder gives for a sub-account as clear and convincing information.
  - Drops the browser and website mandates.
- **Enforcement:** the Attorney General only, up to $2,500 per affected child for negligent violations and $7,500 for intentional ones. There is no developer safe harbor.
- **Litigation:** none reported.
- **What the stores do:** Google says California signals are mandatory from January 2027. No Apple notice specific to California was found.
- **Sources:**
  - [Kelley Drye FAQ](https://www.kelleydrye.com/viewpoints/blogs/ad-law-access/faq-digital-age-assurance-act-california-youth-safety-on-the-internet) (2025-10-21)
  - [Kelley Drye session wrap-up](https://www.kelleydrye.com/viewpoints/blogs/ad-law-access/californias-2026-legislative-session-wraps-a-wave-of-privacy-and-ai-bills-reaches-the-governor-with-key-child-safety-and-ai-measures-signed-into-law) (updated 2026-10-05)
  - [Civ. Code 1798.501](https://codes.findlaw.com/ca/civil-code/civ-sect-1798-501/)
  - [Google regional protections](https://developer.android.com/distribute/age-appropriate-experiences/regional-protections) (2026-12-15)
- **Last verified:** 2026-12-17. Leginfo blocked automated fetches, so check the chaptered AB 1856 text.

## Colorado SB26-051, age attestation on computing devices (`co-sb26-051`)

- **Citation:** C.R.S. 6-30-101 to -105. Signed 2026-06-03, per secondary sources.
- **Effective:** operative 2028-07-01. For existing devices, and for apps last updated on or after 2027-07-01, the signal must be requested before 2029-01-01.
- **Developer duties:**
  - Request the OS age signal at first launch or at account creation.
  - Follow the same "primary indicator", "clear and convincing" and "deemed knowledge" rules as California.
  - Use the signal only for legal compliance, and do not share it.
- **Exemptions:**
  - open-source licenses;
  - apps that process no personal data;
  - apps from free public code repositories.
- **Enforcement:** the Attorney General, up to $2,500 (negligent) or $7,500 (intentional) per minor.
- **Sources:**
  - [Enrolled text](https://www.statebillinfo.com/bills/bills/26/SB26_051_enr.PDF) (2026)
  - [ageverificationlaws.com tracker](https://ageverificationlaws.com/app-stores/) (checked 2026-11-19)
- **Last verified:** 2026-12-17

## Not enacted or out of scope (check again)

- **Federal:**
  - The App Store Accountability Act (H.R. 3149) was reported by House Energy & Commerce in March 2026, with no floor vote. Its Senate version (S. 1586) is still in committee.
  - The KIDS Act (H.R. 7757) passed the House on 2026-06-29. No Senate action was found.
  - COPPA already applies to under-13 users everywhere in the US.
- **Other states:**
  - Virginia SB 237 was carried over to 2027.
  - Kansas, South Dakota and Kentucky bills stalled.
  - No enacted app-store or OS age law was found in SC, OH, MI, NE, AR, GA, FL, NY or IL. This was not checked state by state.
  - South Carolina's 2026 law is a design code, not an app-store act.
- **State social-media minor laws and age-appropriate design codes:** these are separate laws, and many are enjoined. They are not covered here.
- **Outside the US:**
  - Apple's 2026-02-24 post says 18+ downloads are blocked in Australia, Brazil and Singapore unless the user is a confirmed adult.
  - Google lists Brazil as mandatory from January 2027.
  - Verify these before advising non-US launches.

## Questions to put to a lawyer

`scripts/applicability.py` prints them (`LAWYER_QUESTIONS` in that file) whenever a law applies. Add any that come up for this app.
