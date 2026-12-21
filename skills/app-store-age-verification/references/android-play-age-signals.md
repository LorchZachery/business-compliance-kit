# Android: Google Play Age Signals API

Read this when the app ships on Google Play, natively or through React Native or Flutter.

Last verified 2026-12-17. Class and method names below were checked against the public classes in `com.google.android.play:age-signals:0.0.6` (the AAR from Google Maven, inspected with `javap`) and against [Request age signals](https://developer.android.com/google/play/age-signals/request-age-signals) (updated 2026-12-04). The API is still labelled beta. Check the [release notes](https://developer.android.com/google/play/age-signals/release-notes) for anything newer than 0.0.6.

## Facts that trip people up

- **The old API is gone.** `userStatus()` was removed after 0.0.3, along with `VERIFIED`, `SUPERVISED`, `SUPERVISED_APPROVAL_PENDING` and the other values of `AgeSignalsVerificationStatus`, and `mostRecentApprovalDate()`. The class `AgeSignalsVerificationStatus` still ships in the AAR, but nothing returns it. Code or blog posts that use `userStatus()` are out of date.
- **Three steps.** The current flow is:
  1. optional `getApplicableAgeFeatures()`;
  2. `requestAgeSignalsAccess(activity)`;
  3. `checkAgeSignals()`, only when access is `SHARED`.
- **Minimum SDK.** The docs say Android 6.0 (API 23)+. However, the **0.0.6 AAR manifest declares `minSdkVersion="24"`**, so apps with `minSdk` 23 or lower fail the manifest merge. Use `minSdk` 24 or higher.
- **Play-installed builds only.** The app must be installed or updated by Google Play. Otherwise you get `APP_NOT_OWNED`. For local testing, use license testers or `FakeAgeSignalsManager` (see `testing.md`).
- **Regions.** v0.0.6 "will start to return responses for all users by December 11, 2026". Signals are mandatory and verified in Texas now, and in California and Brazil from January 2027. Alabama starts after its Attorney General adopts rules. Utah and Louisiana are not listed on Google's page. See [regional protections](https://developer.android.com/distribute/age-appropriate-experiences/regional-protections).
- **Policy.** Use the data only to provide age-appropriate experiences, not for ads or analytics. Declare it in the Data safety form.

## Dependency

```kotlin
// app/build.gradle.kts
android { defaultConfig { minSdk = 24 } }
dependencies {
    implementation("com.google.android.play:age-signals:0.0.6")
    // For Task.await() in coroutines. Check the latest version before adding.
    implementation("org.jetbrains.kotlinx:kotlinx-coroutines-play-services:1.10.2")
}
```

## Result fields (0.0.6)

The API objects are in package `com.google.android.play.agesignals`, and the constants are in `com.google.android.play.agesignals.model`.

| Call | Returns |
|---|---|
| `getApplicableAgeFeatures(ApplicableAgeFeaturesRequest)` | `features(): Set<Int>`. It contains `ApplicableAgeFeature.MANDATORY_SHARING` where the law makes sharing mandatory, and is empty elsewhere. |
| `requestAgeSignalsAccess(AgeSignalsAccessRequest)` | `ageSignalsStatus(): Int?`, one of `AgeSignalsStatus.SHARED`, `NOT_SHARED` or `VERIFICATION_REQUIRED`. In mandatory US states no in-app prompt is shown. `VERIFICATION_REQUIRED` means "ask the user to open the Play Store to verify". |
| `checkAgeSignals(AgeSignalsRequest)` | `ageLower(): Int?` (0-18, null if not shared), `ageUpper(): Int?` (null for 18+), `ageRangeSource(): Int?`, `significantChangeStatus(): Int?`, `significantChangeApprovalDate(): Date?` and `installId(): String?`. |

Values of `ageRangeSource()`:

- `TIER_A`: self-declared.
- `TIER_B`: set by a parent.
- `TIER_C`: card, email, selfie, ID or tax ID.
- `TIER_D`: ID plus selfie, or a digital ID.

Tiers C and D appear only where verification is mandatory.

Values of `significantChangeStatus()`: `APPROVED`, `PENDING`, `DECLINED` or `UNSPECIFIED`.

Default bands are 0-12, 13-15, 16-17 and 18+. You can set up to 3 custom minimum ages in Play Console under Age signals. They must be at least 2 years apart and can be changed once a year.

## Kotlin: check on launch

```kotlin
import android.app.Activity
import com.google.android.play.agesignals.AgeSignalsAccessRequest
import com.google.android.play.agesignals.AgeSignalsException
import com.google.android.play.agesignals.AgeSignalsManager
import com.google.android.play.agesignals.AgeSignalsRequest
import com.google.android.play.agesignals.ApplicableAgeFeaturesRequest
import com.google.android.play.agesignals.model.AgeRangeSource
import com.google.android.play.agesignals.model.AgeSignalsStatus
import com.google.android.play.agesignals.model.ApplicableAgeFeature
import kotlinx.coroutines.tasks.await

// Send `wire` to the server: the same spelling as iOS, Expo, Flutter and the server's CHECK constraint.
enum class AgeBracket(val wire: String) { UNDER_13("under13"), FROM_13_TO_15("13-15"), FROM_16_TO_17("16-17"), ADULT("18+"), UNKNOWN("unknown") }

data class AgeCheck(
    val bracket: AgeBracket,
    val source: String,                 // TIER_A..TIER_D, not_shared, verification_required, error_<code>
    val mandatory: Boolean?,            // MANDATORY_SHARING applies; null = Play could not say
    val significantChangeStatus: Int?,  // SignificantChangeStatus.APPROVED / PENDING / DECLINED
    val installId: String? = null,      // send to the server to match Play Console's revoked approvals
    val checkedAtMillis: Long = System.currentTimeMillis(),
)

// Conservative: use the lower bound, so a 16-17 band never counts as adult.
fun bracketFor(ageLower: Int?): AgeBracket = when {
    ageLower == null -> AgeBracket.UNKNOWN
    ageLower >= 18 -> AgeBracket.ADULT
    ageLower >= 16 -> AgeBracket.FROM_16_TO_17
    ageLower >= 13 -> AgeBracket.FROM_13_TO_15
    else -> AgeBracket.UNDER_13
}

private fun sourceName(source: Int?): String = when (source) {
    AgeRangeSource.TIER_A -> "TIER_A"
    AgeRangeSource.TIER_B -> "TIER_B"
    AgeRangeSource.TIER_C -> "TIER_C"
    AgeRangeSource.TIER_D -> "TIER_D"
    else -> "unspecified"
}

class AgeSignalsChecker(private val manager: AgeSignalsManager) {
    suspend fun check(activity: Activity): AgeCheck {
        // Own try: if this optional call fails, still ask for the signal, and leave mandatory = null (unknown).
        val mandatory: Boolean? = try {
            ApplicableAgeFeature.MANDATORY_SHARING in manager
                .getApplicableAgeFeatures(ApplicableAgeFeaturesRequest.builder().build()).await().features()
        } catch (e: AgeSignalsException) {
            null
        }
        return try {
            val access = manager.requestAgeSignalsAccess(
                AgeSignalsAccessRequest.builder().setActivity(activity).build()
            ).await()
            when (access.ageSignalsStatus()) {
                AgeSignalsStatus.SHARED -> {
                    val r = manager.checkAgeSignals(AgeSignalsRequest.builder().build()).await()
                    AgeCheck(bracketFor(r.ageLower()), sourceName(r.ageRangeSource()), mandatory, r.significantChangeStatus(), r.installId())
                }
                AgeSignalsStatus.VERIFICATION_REQUIRED -> AgeCheck(AgeBracket.UNKNOWN, "verification_required", mandatory, null)
                else -> AgeCheck(AgeBracket.UNKNOWN, "not_shared", mandatory, null)
            }
        } catch (e: AgeSignalsException) {
            // Retryable: -1..-8 (network, Play Store/Services missing or outdated). Not retryable: -9 APP_NOT_OWNED,
            // -10 SDK_VERSION_OUTDATED, -11 DEVICE_NOT_SUPPORTED, -100 INTERNAL_ERROR.
            AgeCheck(AgeBracket.UNKNOWN, "error_${e.errorCode}", mandatory, null)
        }
    }
}
```

Call it from the launch Activity, because the access request needs an `Activity` to show Play's prompt:

```kotlin
class AgeViewModel : ViewModel() {
    private val _ageCheck = MutableStateFlow<AgeCheck?>(null)  // null = not checked yet: show a loading screen, not the app
    val ageCheck: StateFlow<AgeCheck?> = _ageCheck
    fun onAgeCheck(result: AgeCheck) { _ageCheck.value = result }
}

class MainActivity : ComponentActivity() {
    private val vm: AgeViewModel by viewModels()

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val checker = AgeSignalsChecker(AgeSignalsManagerFactory.create(applicationContext))
        // Check whenever there is no result yet: a rotation during the check cancels it, so the new Activity re-runs it.
        if (vm.ageCheck.value == null) lifecycleScope.launch { vm.onAgeCheck(checker.check(this@MainActivity)) }
        setContent {
            val check by vm.ageCheck.collectAsStateWithLifecycle()
            AppRoot(check)  // show the app, a restricted mode, the fallback gate, or "verify in Play Store"
        }
    }
}
```

What to do with each result:

- **Retryable errors** (-1 to -8): retry with backoff first.
- **`verification_required`, or an error after retries while `mandatory` is `true` or `null` (Play could not say):**
  - For `verification_required`, tell the user to open the Play Store to verify their age.
  - Keep minor restrictions on, and check again on the next launch until it returns `SHARED`.
  - Do not offer a self-declared birthday instead. Ask counsel how long to keep retrying.
- **`not_shared`** (only possible where sharing is optional), **or an error after retries while `mandatory == false`:** use the neutral birthday fallback (see `cross-platform.md`). For 18+ apps, block access until the user passes.

## Significant changes and revocation

- **There is no API to request consent.** Declare each significant change in **Play Console, then Age signals**, with an effective date and an en-US description.
  - You can declare up to 3, at most 90 days ahead, and more than 2 days apart.
  - Google asks the parent.
  - Your app then reads `significantChangeStatus()` and `significantChangeApprovalDate()`.
- **You enforce the result.** Google "will not revoke app access" ([Play Console Help 16569691](https://support.google.com/googleplay/android-developer/answer/16569691)). For a supervised minor whose status is `PENDING` or `DECLINED`, keep the changed features off.
- **Revoked approvals** are listed by `installId` under the **Revoked app approvals** tab in Play Console. You can download them as CSV, and they are kept for 90 days. No API or real-time developer notification is documented.
  - Export the list on a schedule.
  - Disable server access for the matching installs.
  - Store each `installId` in the server's `play_installs` table (see `cross-platform.md`) so you can match them. One account can have several.

## Sources

- [Use the Play Age Signals API](https://developer.android.com/google/play/age-signals/use-age-signals-api)
- [Request age signals](https://developer.android.com/google/play/age-signals/request-age-signals)
- [Handle errors](https://developer.android.com/google/play/age-signals/handle-errors)
- [Test the API](https://developer.android.com/google/play/age-signals/test-age-signals-api)
- [Regional protections](https://developer.android.com/distribute/age-appropriate-experiences/regional-protections)
- [Maven metadata](https://dl.google.com/android/maven2/com/google/android/play/age-signals/maven-metadata.xml): 0.0.6 is the latest, updated 2026-11-19.

**Unverified:**

- These Kotlin samples were not compiled; there is no Kotlin toolchain in the build environment. The names match the 0.0.6 classes.
- The `kotlinx-coroutines-play-services` version above.
- Any minimum Play Store or Play services version.
