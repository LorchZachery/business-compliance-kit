# Google Play App Signing and which fingerprint to register

Last verified: 2026-12-17. Sources: [Sign your app](https://developer.android.com/studio/publish/app-signing) (Play App Signing), [FAQ](https://developer.android.com/developer-verification/guides/faq), Play Console PDF guide (March 2026), [Status API guide](https://developer.android.com/developer-verification/guides/check-registration-status).

## Two keys

- **App signing key:** signs the APKs installed on users' devices. With Play App Signing, Google holds it.
- **Upload key:** signs the app bundle (or APK) you upload to Play. Google checks it, then re-signs with the app signing key.

Play App Signing is required for apps created on Play since August 2021; older apps may still upload self-signed APKs. Both keys' MD5, SHA-1 and SHA-256 fingerprints are on the app signing page in Play Console. Source: [Sign your app](https://developer.android.com/studio/publish/app-signing).

## The rule of thumb

**Register the certificate that signs the APK the user installs.** Devices check the installed package name with its signing certificate, and the Status API checks "package name and certificate fingerprint" pairs. That points to:

| How users get the app | Fingerprint that matters |
|---|---|
| Google Play, with Play App Signing | Play's **app signing key**. Play registers it for you; check the Android developer verification page in Play Console. |
| Google Play, legacy self-signed app (pre-August 2021, not enrolled) | Your own signing key (it is both upload and app signing key). |
| Your website, GitHub releases, Obtainium | The key you sign those APKs with. If that is the upload key, register the upload key as an extra key. |
| A store that re-signs (some open-source repositories, some alternative stores) | The store's key, taken from the APK it serves. |
| Universal APK downloaded from Play's App bundle explorer and shared elsewhere | Play's app signing key (already registered by Play). |

"I use Play App Signing, are my apps claimed automatically? Yes." Source: FAQ (entry updated 2025-09-03). The table's outside-Play rows are an inference from how registration works (package name plus signing certificate, several keys allowed per package); Google does not spell out the Play-plus-sideload case in one sentence **(inference)**.

## Why the app bundle's signature misleads

An `.aab` is signed with the **upload** key. `cert_fingerprint.py` reads that signature and warns about it. If you register only the upload key, Play installs are still covered (Play registers the app signing key), but you may have missed the key your sideloaded APKs use, or registered a key no user ever sees.

## Same key everywhere?

Google's advice: "If you want to use the same signing key across multiple stores, make sure to provide your own signing key when you configure Play App Signing, instead of having Google generate one for you." Source: [Sign your app](https://developer.android.com/studio/publish/app-signing). If Google generated the app signing key, your outside-Play APKs are necessarily signed with a different key, and users cannot update between the Play build and the outside build. Register both keys.

## Key upgrade and rotation

- Play can upgrade the app signing key; the new key signs installs and updates on Android 13 and higher, the old one signs for older versions. Source: [Sign your app](https://developer.android.com/studio/publish/app-signing). Register **both** certificates if both are in use.
- For APKs you sign yourself, APK Signature Scheme v3 and v3.1 carry a proof-of-rotation lineage. `cert_fingerprint.py` prints every signer certificate and the lineage. Register every certificate that installs on supported devices.

## Signals that Play App Signing is in use

`scan_project.py` reports "likely" when it finds Play publishing (Gradle Play Publisher, fastlane supply, Play upload actions, Play store links) together with app bundle builds (`bundleRelease`, `.aab`). An APK with a **source stamp** block (which Google Play adds to APKs it generates) was most likely delivered by Play, so its signer is the app signing key. None of the pages read for this skill states that Play adds source stamps, so treat that hint as **(unverified)** and confirm in Play Console.
