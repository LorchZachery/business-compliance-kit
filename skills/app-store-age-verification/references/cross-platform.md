# React Native / Expo, Flutter, the fallback gate, and the server side

Read this for React Native, Expo or Flutter apps. Also read it for any app when you design:

- the fallback birthday gate;
- how to resolve conflicting age data;
- the server-side storage, enforcement and audit log.

Last verified 2026-12-17.

## Packages

These were checked on npm and pub.dev on 2026-12-17. Check them again before recommending, because they move fast.

| Stack | Package | Version (date) | Notes |
|---|---|---|---|
| Expo / React Native | [`expo-age-range`](https://www.npmjs.com/package/expo-age-range), the official package in the expo/expo repo | 58.0.3 (2026-11-11); `next` is 59.0.0 | Wraps Declared Age Range and Play Age Signals. On Android it bundles age-signals **0.0.4**, so there is no `getApplicableAgeFeatures`. It does not wrap PermissionKit parent consent. Works in bare React Native through Expo Modules (`npx install-expo-modules`). |
| Flutter | [`age_range_signals`](https://pub.dev/packages/age_range_signals) | 0.11.2 (2026-11-23) | Bundles age-signals 0.0.6 and needs Android `minSdk` 24. It does not wrap PermissionKit. Its `status` enum is the plugin's own interpretation. Read `ageLower` and `ageUpper` instead. |
| React Native (Nitro) | `react-native-play-age-range-declaration` 3.0.5, `react-native-age-signals` 0.5.1 | 2026-08 / 2026-09 | Smaller community packages on age-signals 0.0.4. Prefer `expo-age-range` unless the user already uses one of these. |

Neither stack wraps PermissionKit's significant-change consent (`AskCenter` with `SignificantAppUpdateTopic`).

- **Texas minors:** add a small native module that calls the Swift functions in `ios-declared-age-range.md`.
  - Expo: `npx create-expo-module --local`.
  - Flutter: a `MethodChannel` in `AppDelegate.swift`.
- **Adults:** `expo-age-range` and `age_range_signals` both expose `showSignificantUpdateAcknowledgment`.

## Expo / React Native

These names were checked against the `expo-age-range` 58.0.3 type definitions. The code was not compiled.

Add the iOS entitlement in `app.json`:

```json
{ "expo": { "ios": { "entitlements": { "com.apple.developer.declared-age-range": true } } } }
```

```ts
import { Platform } from 'react-native';
import * as AgeRange from 'expo-age-range';

export type Bracket = 'under13' | '13-15' | '16-17' | '18+' | 'unknown';
export type AgeCheck = { bracket: Bracket; source: string; checkedAt: string };

function bracketFor(r: AgeRange.AgeRangeResponse): Bracket {
  const lower = r.lowerBound;
  // iOS: null lower with an upper bound = below your lowest gate. Android: both null = not shared.
  if (lower == null) return r.upperBound != null ? 'under13' : 'unknown';
  if (lower >= 18) return '18+';
  if (lower >= 16) return '16-17';
  if (lower >= 13) return '13-15';
  return 'under13';
}

export async function checkAge(): Promise<AgeCheck> {
  const result = (bracket: Bracket, source: string) => ({ bracket, source, checkedAt: new Date().toISOString() });
  // expo-age-range answers lowerBound 18 (adult) on iOS < 26 and on web. Never trust that.
  if (Platform.OS === 'web') return result('unknown', 'unsupported');
  if (Platform.OS === 'ios' && parseInt(String(Platform.Version), 10) < 26) return result('unknown', 'unsupported');
  try {
    if (Platform.OS === 'android') {
      const access = await AgeRange.requestAgeSignalsAccessAsync();
      if (access !== 'SHARED') return result('unknown', access === 'VERIFICATION_REQUIRED' ? 'verification_required' : 'not_shared');
    }
    const r = await AgeRange.requestAgeRangeAsync({ threshold1: 13, threshold2: 16, threshold3: 18 });
    return result(bracketFor(r), r.ageRangeDeclaration ?? r.ageRangeSource ?? 'unspecified');
  } catch {
    return result('unknown', 'error');
  }
}
```

What to do with an `unknown` bracket:

- `verification_required`, or `error` after retries: keep minor restrictions on and check again on the next launch. No self-declared birthday. You cannot read Play's `MANDATORY_SHARING` through this package, so treat an error as a regulated user.
- `not_shared` (only possible where sharing is optional) or `unsupported`: the fallback birthday gate below.

Other functions in the package:

- `isEligibleForAgeFeaturesAsync()` (iOS 26.2+) returns `null` when unknown.
- `getRequiredRegulatoryFeaturesAsync()` (iOS 26.4+).
- `showSignificantUpdateAcknowledgmentAsync(description)` (iOS 26.4+).
- `setFakeAgeSignals(fake)`, for Android debug builds only.

## Flutter

These names come from the `age_range_signals` 0.11.2 README. The code was not compiled.

Add `com.apple.developer.declared-age-range` = `true` to `ios/Runner/Runner.entitlements`. Set Android `minSdk` to 24 or higher.

```dart
import 'package:age_range_signals/age_range_signals.dart';

/// bracket: 'under13' | '13-15' | '16-17' | '18+' | 'unknown'. source tells the caller what to do with 'unknown'.
typedef AgeCheck = ({String bracket, String source});

String bracketFor(int? lower, int? upper) {
  if (lower == null) return upper != null ? 'under13' : 'unknown';
  if (lower >= 18) return '18+';
  if (lower >= 16) return '16-17';
  if (lower >= 13) return '13-15';
  return 'under13';
}

Future<AgeCheck> checkAge() async {
  try {
    final signals = AgeRangeSignals.instance;
    await signals.initialize(ageGates: [13, 16, 18]);
    final access = await signals.requestAgeSignalsAccess();
    if (access == AgeSignalsAccessStatus.verificationRequired) {
      return (bracket: 'unknown', source: 'verification_required'); // send the user to the Play Store
    }
    if (access != AgeSignalsAccessStatus.shared) return (bracket: 'unknown', source: 'not_shared');
    final result = await signals.checkAgeSignals();
    return (bracket: bracketFor(result.ageLower, result.ageUpper), source: 'signal');
  } catch (_) {
    return (bracket: 'unknown', source: 'error'); // never treat an error as adult
  }
}
```

Handle `verification_required`, `not_shared` and `error` the same way as in the Expo section above.

Other functions in the package:

- `isEligibleForAgeFeatures()` (iOS 26.2+).
- `getRequiredRegulatoryFeatures()` (iOS 26.4+).
- `showSignificantUpdateAcknowledgment(...)`.
- `initialize(useMockData: true)` for tests.

Check the README for how `requestAgeSignalsAccess` behaves on iOS before you rely on the branch above.

## Fallback birthday gate (when there is no platform signal)

Use it only when the platform gives no signal. That covers:

- iOS below 26;
- no store account;
- web;
- users who decline where sharing is optional;
- errors after retries, only for users the platform marks as not regulated (iOS `isEligibleForAgeFeatures == false`, Android `mandatory == false`).

Never use it for a regulated user, or when you cannot tell: `verification_required`, or an error when the platform says the user is regulated or could not say. Keep minor restrictions on and check again on the next launch. Ask counsel how long to keep retrying.

Rules:

- **Start empty.** Never default the picker to today, 2000-01-01 or any other date. A default lets people tap straight through. The scanner flags this.
- **Stay neutral.** Ask for the date of birth without revealing the cutoff ("You must be 18") and without "I am over 18" checkboxes.
- **No easy retries.** Do not allow an immediate retry after a failed gate. Remember the result on the device and on the account.
- **Derive the bracket on the device.** Send only the bracket to the server. Keep the birthdate only if a feature truly needs it, and disclose that in the privacy policy.
- **Signals win.** A self-declared birthday must never raise the bracket above what a platform signal says.

### Resolving conflicting age data

- **Utah and Alabama:** use the lower category.
- **Louisiana:** the store signal controls unless you *know* your data is more accurate. Then use your data or the lower age.
- **California and Colorado:** the signal is the primary indicator unless you have clear and convincing information otherwise.

A safe single rule: `final = min(signal, your other evidence)`, and never move above the signal.

## Server side

The data model stores the bracket, not the birthday:

```sql
CREATE TABLE age_checks (
  account_id        UUID PRIMARY KEY REFERENCES accounts(id),
  bracket           TEXT NOT NULL CHECK (bracket IN ('under13','13-15','16-17','18+','unknown')),
  source            TEXT NOT NULL,      -- apple:selfDeclared|guardianDeclared|confirmed, google:TIER_A..TIER_D, fallback:birthday_gate
  platform          TEXT NOT NULL CHECK (platform IN ('ios','android','web')),
  parental_consent  TEXT NOT NULL DEFAULT 'not_required'
                    CHECK (parental_consent IN ('not_required','pending','approved','declined','revoked')),
  checked_at        TIMESTAMPTZ NOT NULL
);

-- One row per Play install, to match the installIds in Play Console "Revoked app approvals". An account can have several.
CREATE TABLE play_installs (
  install_id  TEXT PRIMARY KEY,
  account_id  UUID NOT NULL REFERENCES accounts(id)
);

-- A parent's decision for each significant change (iOS PermissionKit answer, Android significantChangeStatus).
CREATE TABLE change_consents (
  account_id  UUID NOT NULL REFERENCES accounts(id),
  change_id   TEXT NOT NULL,   -- the feature flag that ships the change
  status      TEXT NOT NULL CHECK (status IN ('pending','approved','declined')),
  PRIMARY KEY (account_id, change_id)
);

-- Audit trail: proves a check happened without storing more personal data.
CREATE TABLE age_audit_log (
  id          BIGSERIAL PRIMARY KEY,
  account_id  UUID NOT NULL,
  event       TEXT NOT NULL,   -- check | consent_requested | consent_approved | consent_declined | consent_revoked | significant_change_notified
  bracket     TEXT,
  source      TEXT,
  at          TIMESTAMPTZ NOT NULL DEFAULT now()
);
```

Rules for the server:

- **Data minimization.**
  - Do not store birthdates, ID images, raw signal payloads or free text.
  - Texas (sec. 121.055(b)) requires deleting the store-provided data once verification is done. Keep only what you need to enforce restrictions, and confirm the retention period with a lawyer.
  - Do not send age data to analytics or ad SDKs. Google's policy forbids it, and the laws limit use to compliance and safety.
- **Server enforcement.** Gate features on the server as well as the client, for example `canUseAdultContent = bracket == '18+'`. A modified client must not unlock adult features.
- **Untrusted client.** The bracket comes from the device, and there is no server API to confirm it. To guard against tampering:
  - Accept downward moves at any time.
  - Accept upward moves only from a platform signal check, never from the fallback gate on an account that already has a minor signal.
  - Log every change.
- **Revocation.**
  - Apple: handle `RESCIND_CONSENT` App Store Server Notifications.
  - Google: import the Play Console revoked-approvals CSV on a schedule, and find each account through `play_installs`.
  - In both cases set `parental_consent = 'revoked'` and cut off access.
- **Significant changes.** Ship new features behind a flag. For minors, enable the flag only when `change_consents.status = 'approved'` for that change. That means a PermissionKit `.approval` on iOS, or `significantChangeStatus == APPROVED` on Android.
- **Re-checks.**
  - Check on every launch; the platforms cache the answer.
  - In Utah and Alabama, do not *prompt* more than once every 12 months unless the account looks transferred or misused.
