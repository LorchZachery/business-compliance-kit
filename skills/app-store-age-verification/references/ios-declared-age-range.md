# iOS: Declared Age Range, PermissionKit and StoreKit

Read this when the app ships on iOS or iPadOS, natively or through React Native or Flutter.

Last verified 2026-12-17 against Apple's documentation JSON (`developer.apple.com/tutorials/data/documentation/...`) and the [age assurance Q&A](https://developer.apple.com/support/age-assurance/). Symbols marked **(verified)** were checked against Apple's symbol pages. Anything marked **(unverified)** needs checking against current docs before you ship. APIs change with point releases, so fetch the docs again if the user's Xcode is newer than 26.5.

## Setup

1. **Build SDK.** Build with Xcode 26.2 or later against the iOS 26.2 SDK or later. Apple says you need this for "all age assurance technologies".
   - To receive the `.confirmed` value, rebuild against the iOS 26.5 SDK or later.
2. **Capability.** Add the **Declared Age Range** capability in Xcode (Signing & Capabilities, then + Capability).
   - This writes the Boolean entitlement `com.apple.developer.declared-age-range` **(verified)**.
   - Without it, requests fail.
3. **Deployment target.** You can keep it below 26. Gate each call with `if #available` and fall back to a birthday gate on older OS versions.
   - Apple's Q&A says accounts on iOS 18 or earlier are not affected by the state-law flows.

| iOS | What you get **(verified)** |
|---|---|
| 26.0 | `AgeRangeService.requestAgeRange(ageGates:_:_:in:)`, SwiftUI `@Environment(\.requestAgeRange)`. Declarations: `.selfDeclared`, `.guardianDeclared`. |
| 26.2 | `isEligibleForAgeFeatures`. PermissionKit `SignificantAppUpdateTopic` and `AskCenter.ask(_:in:)`. StoreKit `AppStore.ageRatingCode`. Sandbox age-assurance testing. |
| 26.4 | `requiredRegulatoryFeatures` returns `Set<RegulatoryFeature>`, with cases `.declaredAgeRangeRequired`, `.significantAppChangeRequiresAdultNotification` and `.significantAppChangeRequiresParentalConsent`. Also `showSignificantUpdateAcknowledgment(in:updateDescription:)` and SwiftUI `@Environment(\.showSignificantUpdateAcknowledgment)`. |
| 26.5 | `.confirmed`, for an age confirmed by card or ID. It replaces the deprecated `.paymentChecked`, `.governmentIDChecked`, `.checkedByOtherMethod` and the `guardian…` variants. |
| 27.0 | New `AgeRangeService.Error` cases `.declinedOnboarding`, `.invalidAccount` and `.network` **(verified to exist)**. PermissionKit `askSignificantChangePermission(for:permissionFlow:in:)` returns `PermissionResult` **(signature verified, behavior unverified)**. |

**`AgeRangeService.ParentalControls.significantAppChangeApprovalRequired` is deprecated.** Use `requiredRegulatoryFeatures` instead.

## Flow on launch and at sign-up

1. **Eligibility.** On iOS 26.2 and later, read `try await AgeRangeService.shared.isEligibleForAgeFeatures`.
   - `true` means a law applies to this account, so you must get the age range.
   - `false` means no law applies. You may still ask, but the person can decline. An 18+ app still needs its own gate.
2. **Duties.** On iOS 26.4 and later, read `requiredRegulatoryFeatures` to learn which duties apply to this person.
3. **Request the range.** Call `requestAgeRange(ageGates: 13, 16, 18)`. These gates map onto the legal brackets.
   - You can pass up to 3 gates, and each resulting range must span at least 2 years.
   - The system may override your gates where a regulation requires it.
   - In regulated regions the person cannot decline.
4. **Map the result** to a bracket using `lowerBound`. It equals the highest gate the person meets. `nil` means they are below your lowest gate.
5. **Store and send** only the bracket, the declaration source and the time to your server.
6. **Ask again on each launch.** The system caches answers until the anniversary of the declaration, so repeat calls are cheap and pick up changes.

```swift
import SwiftUI
import DeclaredAgeRange

// Raw values are the wire spelling shared with Android, Expo, Flutter and the server's CHECK constraint.
enum AgeBracket: String, Codable { case under13, from13to15 = "13-15", from16to17 = "16-17", adult = "18+", unknown }

struct AgeCheck: Codable, Equatable {
    var bracket: AgeBracket
    var source: String      // "selfDeclared", "guardianDeclared", "confirmed", "declined", "unavailable", "birthdayGate"
    var checkedAt: Date
}

// Takes Int? so you can unit-test it: AgeRangeService.AgeRange cannot be built in tests.
func bracket(lowerBound: Int?) -> AgeBracket {
    // lowerBound is the highest gate the person meets; nil means below the lowest gate (13).
    guard let lower = lowerBound else { return .under13 }
    switch lower {
    case 18...: return .adult
    case 16...: return .from16to17
    case 13...: return .from13to15
    default:    return .under13
    }
}

@available(iOS 26.0, *)
struct AgeCheckView: View {
    @Environment(\.requestAgeRange) private var requestAgeRange
    let onResult: (AgeCheck) -> Void

    var body: some View {
        ProgressView().task { await check() }
    }

    private func check() async {
        do {
            switch try await requestAgeRange(ageGates: 13, 16, 18) {
            case .sharing(let range):
                let source = range.ageRangeDeclaration.map { String(describing: $0) } ?? "unspecified"
                onResult(AgeCheck(bracket: bracket(lowerBound: range.lowerBound), source: source, checkedAt: .now))
            case .declinedSharing:
                // Only possible where the law does not force sharing. Show the fallback gate for 18+ content.
                onResult(AgeCheck(bracket: .unknown, source: "declined", checkedAt: .now))
            @unknown default:  // required in Swift 6 mode: the enum is not frozen
                onResult(AgeCheck(bracket: .unknown, source: "unavailable", checkedAt: .now))
            }
        } catch AgeRangeService.Error.notAvailable {
            onResult(AgeCheck(bracket: .unknown, source: "unavailable", checkedAt: .now))
        } catch {
            // .invalidRequest (bad gates), and on iOS 27 .network / .invalidAccount / .declinedOnboarding.
            onResult(AgeCheck(bracket: .unknown, source: "unavailable", checkedAt: .now))
        }
    }
}

/// Call before showing AgeCheckView. nil = iOS below 26.2 (no eligibility API).
/// Throws when the check failed: retry, and do not treat the person as unregulated meanwhile.
func ageAssuranceRequired() async throws -> Bool? {
    guard #available(iOS 26.2, *) else { return nil }
    return try await AgeRangeService.shared.isEligibleForAgeFeatures
}
```

The rest of your app decides what to do with an `.unknown` bracket:

- **Regulated account** (`isEligibleForAgeFeatures == true`), or `ageAssuranceRequired()` threw so you cannot tell, and the check failed after retries: keep minor-only restrictions in place and retry on the next launch. Do not fall back to a self-declared birthday, because the law expects the store's data. Ask counsel how long to keep retrying.
- **Unregulated account (`false`), iOS below 26.2 (`nil`), or no Apple Account:** show the neutral birthday gate (see `cross-platform.md`).
- **18+ app:** block until the result is `.adult`, or until the fallback gate passes where the law allows a fallback.

## Significant changes: parental consent and adult acknowledgment

You decide what is "significant" under the law (see `laws.md`). Apple's Q&A says that until a parent consents, the child must be kept out of the significant update. That can mean the whole app or only the changed features.

```swift
import DeclaredAgeRange
import PermissionKit
import UIKit

@available(iOS 26.4, *)
func significantChangeDuties() async -> Set<AgeRangeService.RegulatoryFeature> {
    (try? await AgeRangeService.shared.requiredRegulatoryFeatures) ?? []
}

// Minor: ask a parent. The answer arrives asynchronously, possibly much later, through responses(for:).
@available(iOS 26.2, *)
func askParentToApprove(_ description: String, from viewController: UIViewController) async throws {
    let question = PermissionQuestion(significantAppUpdateTopic: SignificantAppUpdateTopic(description: description))
    try await AskCenter.shared.ask(question, in: viewController)
}

// Start once at launch (for example in a .task on the root view) and keep it running.
@available(iOS 26.2, *)
func observeParentDecisions(onDecision: @escaping (String, Bool) -> Void) async {
    for await response in AskCenter.shared.responses(for: SignificantAppUpdateTopic.self) {
        onDecision(response.question.topic.description, response.choice.answer == .approval)
    }
}
```

For adults where `.significantAppChangeRequiresAdultNotification` is in the set, show the system sheet:

```swift
import SwiftUI
import DeclaredAgeRange

@available(iOS 26.4, *)
struct WhatsNewGate: View {
    @Environment(\.showSignificantUpdateAcknowledgment) private var acknowledge
    var body: some View {
        Button("Continue") {
            Task { try? await acknowledge(updateDescription: "We added in-app purchases and a new chat feature.") }
        }
    }
}
```

All of these symbols are **verified**:

- `PermissionQuestion(significantAppUpdateTopic:)`
- `AskCenter.shared.ask(_:in:)`
- `responses(for:)`
- `PermissionChoice.Answer.approval` and `.denial`
- `EnvironmentValues.showSignificantUpdateAcknowledgment`

`PermissionButton(question:label:)` also exists as a SwiftUI way to send the question.

For 18+ sandbox scenarios, PermissionKit throws `AskError.notAvailable`. Treat that as "no parent consent needed" and do not block.

**Rating changes:** `AppStore.ageRatingCode` (StoreKit, iOS 26.2+, `static var ageRatingCode: Int? { get async }`) **(verified)**. Store the last value you saw, and treat a change as a significant change. Apple counts a rating change as significant for Texas.

## Server: consent revocation

- When a parent revokes consent, Apple blocks the app from launching and sends an App Store Server Notification V2 with `notificationType` **`RESCIND_CONSENT`** **(verified)**.
- Turn on App Store Server Notifications V2 in App Store Connect, and verify the signed payload with Apple's App Store Server Library.
- On this notification:
  - mark the account "consent revoked";
  - stop server-side processing for it, such as pushes, matching and messaging;
  - keep only what you must keep by law.
- **(unverified)** Which identifier in the payload links the notification to your user. Read the current `RESCIND_CONSENT` payload docs before you write the mapping.

## Common mistakes the scanner finds

- Calling `requestAgeRange` without the entitlement.
- Matching on the deprecated `.paymentChecked` or `.governmentIDChecked` values, which iOS 26.5 no longer returns.
- Treating `.declinedSharing` as an adult.
- Defaulting the fallback birthday picker to today or to a fixed year.
- Shipping a significant change without checking `requiredRegulatoryFeatures`.

## Sources

- [Declared Age Range](https://developer.apple.com/documentation/declaredagerange)
- [Requesting people share their age range](https://developer.apple.com/documentation/declaredagerange/requesting-people-share-their-age-range-with-your-app)
- [Implementing age assurance and permissions (sample)](https://developer.apple.com/documentation/declaredagerange/implementing-age-assurance-and-permissions)
- [PermissionKit `AskCenter`](https://developer.apple.com/documentation/permissionkit/askcenter)
- [Age assurance Q&A](https://developer.apple.com/support/age-assurance/)
- [Testing age assurance in sandbox](https://developer.apple.com/documentation/storekit/testing-age-assurance-in-sandbox)
- [WWDC25 "Deliver age-appropriate experiences in your app"](https://developer.apple.com/videos/play/wwdc2025/299/)
- Apple Developer News: [2025-11-04](https://developer.apple.com/news/?id=2ezb6jhj), [2026-06-03](https://developer.apple.com/news/?id=sg176nne)

The Swift samples above were typechecked on 2026-12-17:

- Xcode 27.3, iOS 27.3 simulator SDK
- deployment target iOS 17.0
- Swift 5 and Swift 6 language modes

They have not been run on a device. Build them in the user's project.
