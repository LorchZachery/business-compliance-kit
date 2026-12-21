# Business setup and required public pages

Last verified: 2026-12. US-centric; ask where the founder lives and adapt. Fees and timelines
change: check the linked official pages before quoting a number. Not legal or tax advice.

Most items here cannot be seen in code. Ask the founder, mark each one Done / Not done / Unknown,
and put the Unknowns under "Not checked". Order matters: several steps take days or weeks.

## The dependency chain (start early)

```
Legal entity (LLC/corp) -> EIN -> business bank account
        -> D-U-N-S number (free, days to weeks) -> Apple organization enrollment + Google Play organization account
        -> Apple Paid Apps Agreement + tax + banking / Google payments profile -> in-app purchases can be tested and sold
Trademark clearance of the app name -> marketing, domain, store listing
Domain + email on it -> support address, Apple org enrollment, legal pages
```

## Entity, tax ID, bank

- **Entity**: an LLC (or corporation) separates personal assets from the app's liabilities and lets the stores show the company, not your name, as the seller. Usually form it in your home state; forming in Delaware/Wyoming while living elsewhere usually means registering there too (double fees). Keep an operating agreement. Annual fees vary by state (e.g. California's minimum is $800/year; verify).
- **EIN**: free from the IRS (irs.gov). Never pay a third-party site for it.
- **Business bank account** in the entity's name; never mix personal and business money (mixing weakens the liability shield). Simple bookkeeping from day one.
- FinCEN beneficial ownership (BOI) reports: since a March 2025 interim rule, US-formed companies are exempt; foreign companies registered in the US may still need to file (verify current rule at fincen.gov/boi).
- Sales tax / VAT: Apple and Google collect and remit tax on in-app sales in most places. Web sales (Stripe, etc.) are your responsibility; use a tax tool.

## D-U-N-S and developer accounts

- **D-U-N-S number**: free from Dun & Bradstreet. Apple has a lookup/request tool (https://developer.apple.com/support/D-U-N-S/); Apple says allow up to 5 business days from D&B, then up to 2 business days for Apple to receive it. The legal name and address must match your entity's registration exactly. Avoid paid "expedite" services.
- **Apple Developer Program** (verify fee, currently $99/year): enroll as an **organization** to show the company as seller. Requirements: a legal entity (no DBAs or trade names), D-U-N-S, a work email on the company's domain, authority to sign for the company. An individual enrollment shows **your personal legal name** on the App Store. Switching later is possible but slower.
- **Google Play Console** (verify fee, one-time registration): an **organization** account needs a D-U-N-S number, and the legal name and address must match the Google payments profile. A **personal** account shows your name and, since late 2023, new personal accounts must run a 12-tester, 14-day closed test before production (store-review-checklist.md). Organization accounts skip that test.
- Contact details shown publicly: Apple shows trader address/phone/email on EU product pages if you declare trader status; Google Play shows developer contact details. Use a business address (registered agent or virtual mailbox) and a business phone, not your home.

## Before any purchase or subscription

- Apple: sign the **Paid Apps Agreement** and complete tax forms and banking in App Store Connect > Business. In-app purchases cannot be fully tested in sandbox/TestFlight or sold until this is active.
- Apple **Small Business Program**: reduced commission (15%) for developers under $1M a year; you must apply (verify current terms).
- Google: set up a **payments profile / merchant account** and link it to Play Console before creating paid apps or in-app products. Google's service-fee tiers changed in 2026 (verify current rates and whether enrollment is needed).
- Subscription businesses: consider a subscription backend (RevenueCat, Adapty...) and check auto-renewal laws (laws-by-app-category.md).

## Name and brand

- **Trademark clearance before marketing**: search the USPTO trademark database (https://tmsearch.uspto.gov), both app stores, domain names and social handles for the same or confusingly similar names in software (Class 9 downloadable software, Class 42 SaaS). A conflict found after launch can force a rename. A full clearance search by a trademark attorney is worth it if you are investing in the brand. Filing costs a few hundred dollars per class at the USPTO (verify current fee).
- Register the domain and matching handles.

## If users can post, upload, or message (UGC)

- **DMCA designated agent**: register with the US Copyright Office's DMCA Designated Agent Directory (https://www.copyright.gov/dmca-directory/). Fee: $6; renew every 3 years or the designation lapses. Needed for safe harbor against copyright claims over user uploads. Terms need a notice-and-takedown process and a repeat-infringer policy.
- **NCMEC CyberTipline**: US providers must report apparent child sexual abuse material they become aware of (18 U.S.C. 2258A; the 2024 REPORT Act extended evidence preservation to one year). If users can share photos, video or messages, register as an electronic service provider with NCMEC (ESPteam@ncmec.org) **before launch** so you can report, and write an internal procedure (preserve, report, do not re-share, remove).
- **TAKE IT DOWN Act**: platforms hosting user content must have a clear notice-and-removal process for non-consensual intimate images and remove valid reports within 48 hours (FTC enforcement since May 19, 2026). See laws-by-app-category.md.
- Moderation tooling: report, block, review queue, audit log of actions.

## Insurance (worth asking a broker about)

- Cyber liability (breach response, notification costs).
- Technology errors and omissions (E&O) (your app fails and a user or client loses money).
- Media liability (defamation or IP claims from content), relevant for UGC apps.
- General liability is less relevant for pure software but some platforms or partners require it.

## Required public pages (all on your own domain, all naming the legal entity)

| Page | Needed when | Notes |
|---|---|---|
| Privacy policy | Always (both stores require a URL) | Must match the code (privacy-and-store-labels.md) |
| Terms of service / EULA | Always; required for subscriptions | Liability limits, acceptable use, UGC license, termination, governing law, subscription terms, DMCA process, Section 230-friendly content terms |
| Account deletion page | App has accounts | Google Play requires a web link; explain what is deleted and kept, and how long it takes |
| Child safety standards (CSAE) page | Social, dating, chat, UGC apps | Google Play requires it for Social and Dating apps; link from terms/community guidelines |
| Community guidelines | UGC apps | What is not allowed and what happens |
| Support / contact | Always | Support email **on your domain** (not gmail); both stores show a support URL |
| Copyright / DMCA page | UGC apps | Agent contact + takedown steps |
| Consumer health data privacy policy | Health/fitness data and WA/NV users | Separate page, linked from the homepage (WA MHMDA) |
| Subscription / cancellation info | Auto-renewing plans | How to cancel on each platform; auto-renewal law disclosures |
| EU trader / imprint info | Selling in EU as a trader | Address, phone, email; matches App Store Connect trader declaration |

Check each URL loads (no 404, no login wall), shows the entity name, and is linked from inside the app where required (privacy policy, terms on paywalls, deletion path).
