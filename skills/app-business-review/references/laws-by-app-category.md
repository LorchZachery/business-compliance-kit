# Laws by app category (US state, federal, EU/UK)

Last verified: 2026-12. **This file is a map, not the law.** Statuses move monthly (new state
laws, injunctions, delayed effective dates). Before stating that a law applies, its date, or its
penalty, search for its current status and cite the source with the date you checked. If you
cannot browse, say "as of 2026-12, confirm with a lawyer".

How to decide what applies: who the users are (age), where they are (state/country), what data
the app touches (health, location, biometrics, kids), and what it does (subscriptions, dating,
social/UGC, AI chat). State assumptions in the report.

## Subscriptions and auto-renewal

- **California Automatic Renewal Law** (Bus. & Prof. Code §17600 et seq.; AB 2863 amendments apply to contracts made, amended or extended from July 1, 2025): clear and conspicuous terms before purchase, express affirmative consent to the renewal, acknowledgment with cancellation info, free-trial conversion disclosures, notice before material price changes, annual reminders, and online cancellation as easy as sign-up ("click to cancel").
- About 30 states have auto-renewal laws (e.g. NY, CO, VA, MN, IL); some stricter than California. Check the states where users are.
- Federal: FTC enforces ROSCA. The FTC "Click-to-Cancel" rule was vacated by the 8th Circuit in July 2025; the FTC restarted rulemaking in 2026 (check status).
- In-app subscriptions through Apple/Google: the store handles billing and cancellation mechanics, but **your paywall disclosures still matter** (price, period, renewal, trial terms, how to cancel). Web subscriptions (Stripe) carry the full burden.

## Health, fitness, wellness, period/fertility, mental health

- **Washington My Health My Data Act** (RCW 19.373): very broad "consumer health data" (includes inferences, location near health facilities). Separate consent to collect and to share, written authorization to sell, a separate Consumer Health Data Privacy Policy linked from the homepage, deletion rights, geofencing ban near health facilities. **Private right of action.** No revenue threshold.
- **Nevada SB 370**: similar, narrower; Attorney General enforcement. **Connecticut**: consumer health data rules inside the CTDPA. Maryland (MODPA) restricts sensitive data, including health, and bans its sale. New York's health privacy bill was vetoed in Dec 2025 (check for a new version).
- **FTC Health Breach Notification Rule** (amended 2024): covers most health apps not under HIPAA. A "breach" includes unauthorized *disclosure*, e.g. sending health data to an analytics or ad SDK without authorization. Notify users, the FTC, and sometimes media.
- HIPAA applies only if you are, or work for, a covered entity (provider, insurer). Most consumer apps are not, but the FTC and states still apply.
- Store rules: Apple 5.1.3 and 1.4.1; Google Play Health apps declaration.

## Dating, social, chat, user-generated content

- **TAKE IT DOWN Act** (federal, signed May 2025; platform duties enforced by the FTC since May 19, 2026): platforms that host user content must offer a clear, plain-language notice-and-removal process for non-consensual intimate images (including AI-generated) and remove valid reports and known copies within **48 hours**. Civil penalties per violation.
- **Section 230** (47 U.S.C. §230) protects hosting user content and good-faith moderation; it does not cover your own content, federal criminal law, or IP claims. Terms should say users own and are responsible for their content and grant you a license to host it, and that you may remove content.
- **DMCA** safe harbor for user uploads: registered agent ($6, renew every 3 years), takedown process, repeat-infringer policy (business-setup.md).
- **CSAM**: report to NCMEC (18 U.S.C. 2258A), Google Play Child Safety Standards (business-setup.md, store-review-checklist.md).
- **Dating apps**:
  - New Jersey Internet Dating Safety Act (N.J.S.A. 56:8-168 et seq.): disclose whether you run criminal background screenings (prescribed bold capital format on sign-up pages) and provide safety awareness notifications. NJ has enforced this against major apps.
  - New York General Business Law §394-cc: safety awareness notification to NY members; a 2024 law added duties about banned members (check effective date).
  - Illinois Internet Dating Safety Act: background-screening disclosure (check citation and text).
  - California Civil Code §1694 et seq. (dating service contracts; online rules added 2018): contract terms, cancellation by email within 3 business days, refunds, safety-awareness information, and a way to report other users. Note: §1694 is the dating-contract law, not the auto-renewal law.
  - Other states (e.g. Texas) have similar disclosure laws; search for the states you launch in.
- State social-media laws for minors (age verification, parental consent, design codes) are numerous and many are enjoined; treat under "Kids and teens" below.
- **EU Digital Services Act** (if offering to EU users): all hosting services need a single point of contact, terms that explain moderation, notice-and-action for illegal content, statements of reasons when removing content; "online platforms" add internal complaint handling and more (micro and small enterprises are exempt from some platform duties, check Art. 19); a legal representative in the EU if you have no establishment there. Apple/Google also require DSA trader status declarations.

## Kids and teens

- **COPPA** (under 13; child-directed or actual knowledge): verifiable parental consent before collecting personal information, limits on ads and third-party SDKs, retention policy. The amended COPPA Rule took effect June 23, 2025 with compliance required by April 22, 2026 (written security program, separate consent for third-party disclosure, data retention policy).
- If the app isn't for kids, say so in the terms and policy, set a minimum age, and avoid kid-appeal signals; an age gate helps but must not nudge kids to lie.
- **App-store age laws** (Utah, Texas, Louisiana, Alabama, California AB 1043 and more): require age signals from app stores and parental consent flows; dates have moved repeatedly (in mid-2026: Texas in effect pending litigation, Utah compliance pushed to May 2027, Louisiana to July 2027, Alabama January 2027). **Do not analyze these in depth here**: flag that they may apply and recommend a dedicated age-assurance compliance review.
- Apple Kids Category / Google Families policy if targeting children.

## AI features

- Apple 5.1.2(i): permission before sending personal data to third-party AI (store-review-checklist.md).
- **California SB 243** (companion chatbots, effective Jan 1, 2026; annual reports from July 1, 2027): disclose that the user is talking to AI, suicide/self-harm protocols, extra protections when the operator knows the user is a minor; private right of action. New York has a similar companion law. Applies to "companion" style chat, not customer-service bots.
- **EU AI Act Article 50** transparency duties (tell users they are interacting with AI; label deepfakes) apply from August 2, 2026; the machine-readable marking duty for generated content was delayed by the 2026 Digital Omnibus (check date).
- Disclose model providers in the privacy policy; check provider data-retention and training settings; age rating must reflect possible output.

## General privacy laws

- **CCPA/CPRA** (California): applies above revenue or data-volume thresholds (revenue threshold is inflation-adjusted; check current figure) or if you make half your revenue from selling/sharing data. If it applies: notice at collection, rights requests, "Do Not Sell or Share" if ad/attribution SDKs send data for cross-context advertising, honoring Global Privacy Control signals, sensitive-data limits.
- About 20 other states have comprehensive privacy laws (e.g. VA, CO, CT, TX, OR, MT, IA, DE, NJ, NH, MN, MD, TN, IN, KY, RI, NE). Thresholds vary; Texas and Nebraska apply to almost any business that is not a small business, and most require **opt-in consent for sensitive data** (precise location, health, sexual orientation, biometrics, children's data). Check the current list.
- Biometrics: Illinois BIPA (face geometry, voiceprints; written consent; private right of action), Texas and Washington biometric laws.
- **GDPR / UK GDPR** (offering to EU/UK users, even from the US): lawful basis per purpose, consent before non-essential cookies/SDK tracking (ePrivacy), data processing agreements with every processor, transfer mechanism (SCCs or EU-US Data Privacy Framework), rights requests within one month, breach notification within 72 hours, Art. 27 representative if no EU/UK establishment, records of processing.
- Email/SMS: CAN-SPAM (unsubscribe, physical address in marketing email); TCPA (prior express consent for marketing texts; OTP texts are transactional); US A2P 10DLC or toll-free verification required by carriers for app-to-person SMS.
- Accessibility: ADA claims target apps and websites; the European Accessibility Act applies since June 28, 2025 to many consumer digital services (microenterprise exemption for services). Note obvious gaps only.

## Terms of service: sections to expect

Acceptance and eligibility (minimum age), account rules, acceptable use, user content license and responsibility, moderation and termination, DMCA / IP, subscriptions and auto-renewal, refunds (store rules for IAP), disclaimers and limitation of liability, indemnity, dispute resolution (arbitration clauses need care), governing law, changes to terms, contact with legal entity name. AI apps: output disclaimer and acceptable-use for prompts.
