# Report template

Write the report as one markdown document (save it as `app-business-review.md` in the repo root
if you can write files; otherwise return it in chat). Plain English, short sentences, no filler.
Every finding has evidence. Keep the whole report readable in about 10 minutes.

```markdown
# Business review: <App name> (<platforms>), <date>

> Not legal advice. This review reads code and public pages to find risks and prepare questions
> for a lawyer and accountant. It does not replace them.

## Verdict
<One line: Ready / Ready after Must-fix items / Not ready>. <Count> Must fix, <count> Should fix, <count> Nice to have.

## Summary
<3-5 sentences: what the app does, who uses it, where, how it makes money, the top 3 risks.>
Assumptions: <users' location, ages, business status... anything you assumed>.

## Must fix before launch
| # | Area | Issue | Evidence | Fix | If skipped |
|---|---|---|---|---|---|

## Should fix
(same table)

## Nice to have
(same table, may be a short list)

## Data inventory
| Data | Collected where | Stored | Sent to | Why | Linked | Tracking |
|---|---|---|---|---|---|---|

## Draft store privacy answers
App Store privacy label (table) · Google Play Data safety (table) · PrivacyInfo.xcprivacy changes.
Mark: "Draft, verify each row in App Store Connect / Play Console."

## Business setup checklist
| Item | Status (Done / Not done / Unknown) | Next step |
|---|---|---|
Entity · EIN · bank · D-U-N-S · Apple org account · Play org account · Paid Apps Agreement · Play payments profile ·
trademark search · DMCA agent · NCMEC registration · insurance · required public pages

## Hosting cost
<cost_model.py table> · assumptions · top savings (file:line) · cliffs · price for target margin.

## Open-source licenses
<flagged packages, or "no copyleft or unknown licenses found in N packages">.

## Not checked
<What you could not see: other repos, dashboards, store console answers, runtime behavior, laws outside listed states.>

## Questions for a lawyer
1. <Short, specific, tied to a finding, e.g. "Our app sends chat text to OpenAI; is our consent screen enough under Apple 5.1.2(i) and the WA MHMDA if users mention health?">

## Sources checked
<URL — what it says — date checked>
```

## Writing one finding

Each row answers five things in plain words:

- **Issue**: what is wrong, one sentence.
- **Evidence**: `file:line` or URL. More than one is fine.
- **Why it matters**: the rule or law and the consequence (rejection, removal, fine, lawsuit, money).
- **Fix**: concrete and small enough to act on today; offer to make code changes.
- **If skipped**: what realistically happens.

Example:

| # | Area | Issue | Evidence | Fix | If skipped |
|---|---|---|---|---|---|
| 1 | Store / privacy | DiskSpace API used but not declared in the privacy manifest | `ios/App/Storage.swift:41` (volumeAvailableCapacityForImportantUsageKey); `ios/App/PrivacyInfo.xcprivacy` | Add `NSPrivacyAccessedAPICategoryDiskSpace` with reason `E174.1` (checking space before writing) | App Store Connect rejects the upload; no release until fixed |
| 2 | Legal / privacy | Policy says "we never share your data" but crash reports go to Sentry and chat text to OpenAI | `privacy.html` para 3; `package.json` (@sentry/react-native); `supabase/functions/chat/index.ts:12` | Replace with a list of processors and what each receives; add in-app consent before the first AI request | Deceptive-practice exposure (FTC/state AGs) and Apple 5.1.2(i) rejection |

## Severity rules

- **Must fix**: store will reject or remove the app; a law with penalties clearly applies and is not met; a public promise is false; launch is blocked (no agreement, no org account when the plan needs it); real risk of data exposure or unbounded cost (secret keys in client code, no rate limit on paid APIs).
- **Should fix**: likely review delay or follow-up; legal exposure that depends on growth or location; cost that bites at 10k+ users; missing business protection (trademark, insurance).
- **Nice to have**: polish, hygiene, future-proofing.

When unsure between two levels, pick the higher one and say why in one line.
