# Test plan: age signals, fallbacks, consent and revocation

Read this when writing the test plan or the tests themselves. Last verified 2026-12-17.

## Apple: sandbox (iOS / iPadOS 26.2+)

Source: [Testing age assurance in sandbox](https://developer.apple.com/documentation/storekit/testing-age-assurance-in-sandbox).

1. Turn on **Developer Mode** on the test device.
2. Open **Settings → Developer → Sandbox Apple Account** and sign in with a sandbox tester from App Store Connect.
3. Tap the account, then **Manage**, then one of:
   - **Age Assurance**: pick a scenario.
   - **Revoke App Consent**: enter your bundle ID and tap Revoke Consent. The device shows "Notification Triggered" and your sandbox App Store Server Notifications URL receives `RESCIND_CONSENT`.
4. Relaunch the app and check what `requestAgeRange`, `isEligibleForAgeFeatures`, `requiredRegulatoryFeatures` and PermissionKit return.

Scenarios Apple listed on 2026-12-17 (the names may change):

| Scenario | `ageRangeDeclaration` |
|---|---|
| Under 13, approved | `guardianDeclared` |
| 13-15, approved | `guardianDeclared` |
| 16-17, declined | `guardianDeclared` |
| 18+, not confirmed | `selfDeclared` |
| 18+, confirmed, with and without a significant change applicable | `confirmed` |

For 18+ scenarios, PermissionKit throws `AskError.notAvailable`.

Unit-test the pure logic, such as the `bracket(lowerBound:)` mapping and your gating rules, with plain values. It takes `Int?` because you cannot construct `AgeRangeService.AgeRange` yourself.

## Google: FakeAgeSignalsManager and license testers

`FakeAgeSignalsManager` ships in the same artifact, in package `com.google.android.play.agesignals.testing`. Its setters, checked against 0.0.6:

- `setNextApplicableAgeFeaturesResult` and `setNextApplicableAgeFeaturesException`
- `setNextAgeSignalsAccessResult` and `setNextRequestAgeSignalsAccessException`
- `setNextAgeSignalsResult` and `setNextAgeSignalsException`

```kotlin
val fake = FakeAgeSignalsManager().apply {
    setNextApplicableAgeFeaturesResult(
        ApplicableAgeFeaturesResult.builder().setFeatures(setOf(ApplicableAgeFeature.MANDATORY_SHARING)).build())
    setNextAgeSignalsAccessResult(
        AgeSignalsAccessResult.builder().setAgeSignalsStatus(AgeSignalsStatus.SHARED).build())
    setNextAgeSignalsResult(
        AgeSignalsResult.builder()
            .setAgeLower(13).setAgeUpper(15)
            .setAgeRangeSource(AgeRangeSource.TIER_B)
            .setSignificantChangeStatus(SignificantChangeStatus.PENDING)
            .setInstallId("fake_install_id_123")
            .build())
}
// Inject `fake` where you would use AgeSignalsManagerFactory.create(context).
// requestAgeSignalsAccess needs an Activity: use Robolectric or an instrumented test.
// Error path: fake.setNextAgeSignalsException(AgeSignalsException(AgeSignalsErrorCode.NETWORK_ERROR))
```

To test against the real service, add the tester's Google account as a **license tester** in Play Console and install a build whose package name matches the Play listing. A sideloaded debug build works for license testers. Otherwise use an internal testing track.

Cross-platform test hooks:

- `expo-age-range`: `setFakeAgeSignals(...)`, Android debug builds only.
- `age_range_signals`: `initialize(useMockData: true)`.

## Test matrix

Run every row on iOS and on Android. Expected results:

| # | Case | Expected |
|---|---|---|
| 1 | Adult signal (iOS `confirmed` or `selfDeclared`; Android `ageLower` 18) | Full app. Bracket `18+` stored with its source and time, and no birthdate. |
| 2 | 16-17 signal | Teen defaults. Blocked from an 18+ app. |
| 3 | 13-15 signal | Teen defaults. Blocked from an 18+ app. |
| 4 | Under-13 signal | Blocked, or the COPPA-compliant kids experience. No data collection beyond what COPPA allows. |
| 5 | Regulated user with no verification yet (Android `VERIFICATION_REQUIRED`) | "Verify in the Play Store" message. No self-declared fallback. Minor restrictions stay on. |
| 6 | Unregulated user declines | Fallback birthday gate. Picker starts empty. Cutoff not revealed. |
| 7 | iOS below 26, or a web build | Fallback gate. Expo's default "adult" answer is ignored. |
| 8 | Platform error (iOS `notAvailable` / `network`; Android -3 `NETWORK_ERROR`) | Retry. Regulated user, or the platform could not say: minor restrictions stay on, no fallback, check again next launch. Unregulated user: fallback gate. Never treated as adult. |
| 9 | Fallback says 18+ but the signal says 16-17 | Stays `16-17`. A signal can never be raised by self-declaration. |
| 10 | Significant change for a minor | Feature hidden until parent approval (iOS `.approval`; Android `significantChangeStatus == APPROVED`). Declined keeps it off. |
| 11 | Significant change for an adult (iOS 26.4+ `significantAppChangeRequiresAdultNotification`) | System acknowledgment sheet shown once. |
| 12 | Consent revoked (sandbox Revoke App Consent; Play Console revoked list) | Server marks `revoked` and cuts access. Audit log has a `consent_revoked` event. |
| 13 | Age rating changes (`AppStore.ageRatingCode` differs from the stored value) | Handled as a significant change. |
| 14 | Relaunch | The signal is re-requested. The audit log grows by one `check` row, with no personal data. |
| 15 | Modified client posts `18+` for an account with a minor signal | Server rejects the upward move. |

## Release checklist

- Run `scripts/scan_age_gating.py` again. It should report no MUST items.
- Update the privacy policy: age data collected, its source (Apple or Google), purpose (compliance and safety only), retention, and no sharing.
- Update the App Store age rating questionnaire and privacy nutrition label. Apple's new age-rating descriptors must be declared by 2027-01-12 ([Apple, 2026-11-02](https://developer.apple.com/news/?id=yxkh08us)).
- Update Google Play's content rating (IARC) and the Data safety form.
- Write down what counts as a "significant change" for this app. Check that the release process notifies the stores before shipping one: PermissionKit plus App Store Connect on Apple, and Play Console → Age signals on Google.
