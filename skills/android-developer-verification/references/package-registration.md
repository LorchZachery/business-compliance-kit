# Registering package names and signing keys

Last verified: 2026-12-17. Sources: [Android Developer Console guide](https://developer.android.com/developer-verification/guides/android-developer-console), [Console API guide](https://developer.android.com/developer-verification/guides/developer-console-api), [open-source registration guide](https://developer.android.com/developer-verification/guides/open-source-app-registration), [FAQ](https://developer.android.com/developer-verification/guides/faq), Play Console PDF guide (March 2026).

## What gets registered

A **package name** (the `applicationId`, for example `com.acme.app`) plus one or more **signing keys**, each identified by the **SHA-256 fingerprint of its public certificate**. Devices check the pair: the package name of the APK being installed and the certificate that signed it.

Every distinct package name users install needs its own registration. That includes:

- each product flavor or build type with a different `applicationIdSuffix` that you ship (for example `com.acme.app.free`, `com.acme.app.beta`);
- each white-label or regional app id;
- a Wear OS or TV app only if its package name differs from the phone app's.

Debug builds you install with ADB or Android Studio need no registration (ADB is exempt). Debug builds you send to testers through another channel do, once enforcement reaches them.

Use `scripts/scan_project.py` to list the package names a repo ships, and `scripts/cert_fingerprint.py` on the built APKs to get the real package name and fingerprint.

## Steps in the Android Developer Console

1. **Packages** page: **Register package name**, enter the package name.
2. **Add key**: paste the SHA-256 certificate fingerprint (colon-separated hex, as keytool and `cert_fingerprint.py` print it). The status becomes **In review**.
3. **Prove ownership** (existing package names only): the console gives a snippet. Put it in a file named `assets/adi-registration.properties` in the app (for a Gradle project: `app/src/main/assets/adi-registration.properties`), build an APK, **sign it with the private key you are registering**, and upload it. This APK is used only for the check; it does not have to be the one you ship.
4. You get an email when the package name is **Registered**.

In Play Console the same flow is on the **Android developer verification** page (Register package name, Add key, Upload APK).

Source: Android Developer Console guide; Play Console PDF guide (March 2026): "This APK is used only for the purpose of verifying ownership, and you won't need to upload the actual APK that you distribute."

### New vs existing package names

- **New** (never seen on any Android device): give the public certificate; no APK upload needed.
- **Existing**: you must prove you hold a known private key, unless you already verified that key for another package name in the same account; then the APK upload is skipped.
- Keys marked "requires justification" also need a written business reason. Google reviews it in up to 24 hours.

Source: Console API guide.

### Who gets an existing package name (duplicate rules)

When several keys have been seen with one package name, Google decides by install counts:

1. **Majority:** the key with over 50% of known installs has priority. Others must use another name or ask for an exception.
2. **Sizeable cluster:** if no key has a majority, every key with **50 or more installs** can register.
3. **First come, first served:** if no key has 50 installs, any known key can register; once one does, the rest must request permission.

Source: Android Developer Console guide. Practical advice from Google: "Unless you have a legitimate reason to share the package name, we recommend adopting a new one" (Play Console PDF guide).

### Several keys for one package name

Allowed. Add every certificate that signs APKs your users install, for example your own key for GitHub releases, a store's key for a store that re-signs, and Play's app signing key. Source: FAQ ("The Android Developer Console lets you add and verify multiple signing keys for a single package", entry updated 2026-03-23).

### Lost key

"If you lose your signing key you won't be able to register your packages." Source: FAQ (entry updated 2026-03-23). With Play App Signing, Google holds the app signing key, so a lost **upload** key does not block registration of Play installs (see `play-app-signing.md`).

## Getting the SHA-256 fingerprint

Prefer the built APK, because it is what devices see:

```bash
python3 scripts/cert_fingerprint.py app/build/outputs/apk/release/app-release.apk
# or, with the Android SDK:
apksigner verify --print-certs app-release.apk
```

From a keystore (asks for the password itself; never put the password on the command line or in chat):

```bash
keytool -list -v -keystore release.jks -alias upload
```

From Gradle: `./gradlew signingReport` lists the SHA-256 of each variant's signing config.

For Google Play: Play Console, App integrity (Play app signing). Older menus: Release > Setup > App signing. Source for the older path: [Sign your app](https://developer.android.com/studio/publish/app-signing). The current menu name "Test and release > App integrity" is **(unverified)**.

The **Android Developer ID Status API** takes the fingerprint as lowercase hex without colons; `cert_fingerprint.py` prints both forms.

## Automating (CI/CD)

- Check status: Android Developer ID Status API (API key, 1,000 requests per day by default).
- Register and prove ownership: Android Developer Console API (OAuth 2.0 user consent with a stored refresh token for CI; service accounts are not supported). Stores that manage signing keys can verify ownership on the developer's behalf.

Source: [check registration status](https://developer.android.com/developer-verification/guides/check-registration-status), [Console API guide](https://developer.android.com/developer-verification/guides/developer-console-api).

## Open-source repositories that re-sign apps (F-Droid and others)

If the repository signs with **your** key (for example, reproducible builds that ship your signature), register your key as usual.

If it **re-signs with its own key**:

1. Register the package name and your key.
2. After the repository publishes the app, download the APK it serves, extract its SHA-256, and **Add key**.
3. For an existing app, prove ownership through the repository: add the `adi-registration.properties` snippet to the source, publish a new version through the repository, download that APK and upload it to the console.

Repositories that integrate the Console API can register on your behalf; you still need a verified account. Source: [open-source registration guide](https://developer.android.com/developer-verification/guides/open-source-app-registration).

## NDA and confidential apps

Verification "does not collect information about the app content or functionality". Source: FAQ (entry updated 2026-03-25).

## Common mistakes

- Registering the **upload key** instead of the key users' devices see (see `play-app-signing.md`).
- Registering the **debug key**. `cert_fingerprint.py` flags `CN=Android Debug`.
- Forgetting a shipped suffix variant (`.beta`, `.free`).
- Trusting a combined suffix blindly. When several flavors each add an `applicationIdSuffix`, `scan_project.py` joins them in the order the Android Gradle plugin is understood to use (default config, then flavors from the last dimension to the first, then the build type); that order is **(unverified)** here, so confirm with a built APK.
- Keeping the Flutter or template id `com.example.*`. Pick a unique package name you control before registering.
- Leaving `adi-registration.properties` in releases is harmless as far as Google's docs say, but there is no reason to ship it; remove it after the upload **(unverified: Google does not say either way)**.
