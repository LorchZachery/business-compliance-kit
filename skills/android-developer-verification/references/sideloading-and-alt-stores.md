# Sideloading, the advanced flow, ADB and alternative stores

Last verified: 2026-12-17. Sources: [FAQ](https://developer.android.com/developer-verification/guides/faq), [2026-03-19 post](https://developer.android.com/blog/posts/android-developer-verification-balancing-openness-and-choice-with-safety), [guides](https://developer.android.com/developer-verification/guides), [distributor resources](https://developer.android.com/developer-verification/guides/distributor-resources), [open-source registration guide](https://developer.android.com/developer-verification/guides/open-source-app-registration).

## Can users still sideload?

Yes, three ways:

1. **Registered app from any source.** If the app's package name and signing key are registered to a verified developer, installing from a website, GitHub, F-Droid or any store works as before. "As long as your apps are registered, your users' install experience will stay the same." (FAQ, entry updated 2026-06-18.)
2. **ADB.** `adb install` works without registration and without the advanced flow's waiting period. Intended for developers and testing. (FAQ, entries updated 2025-09-03 and 2026-03-23.)
3. **Advanced flow** for unregistered apps (launched August 2026). One-time setup on the device:
   1. Turn on developer options.
   2. Confirm no one is coaching you (anti-scam check).
   3. Restart the phone and sign in again.
   4. Wait **one day (24 hours)**, then confirm with fingerprint, face unlock or the device PIN.
   5. Choose to allow unverified installs for **7 days or indefinitely**. Each install still shows an unverified-developer warning with **Install anyway**.

   Developer options can be turned off again afterwards. There is no ADB command to skip the 24-hour wait. If the advanced flow is turned off, **installs and updates of unregistered apps fail** (ADB still works). (FAQ, entries updated 2026-03-23 to 2026-05-11; 2026-03-19 post.)

## Limited distribution (for small groups)

A free Android Developer Console account lets you register apps and share them with up to 50 devices whose users accept an invitation (QR code or link). No government ID. See `account-types.md`.

## Alternative stores

- **Participating stores** (checked first, from 2026-09-30 in four countries and from January 2027 globally): Google Play, Samsung Galaxy Store, HONOR App Market, OPPO App Market, Transsion Palm Store, vivo V-Appstore, Xiaomi GetApps.
- **Other stores**: Google's distributor guide says protections will be in effect for other stores by March 2027, covering "all installation sources and third-party stores", rolling out gradually by country.
- Stores can integrate the Android Developer Console API to register apps for developers (OAuth delegation) and to verify ownership of store-managed keys. A store may still list unregistered apps; Google suggests it tells users they will need the advanced flow.

Sources: [guides](https://developer.android.com/developer-verification/guides), [distributor resources](https://developer.android.com/developer-verification/guides/distributor-resources).

## F-Droid and open-source apps

- Registration is not required to stay **listed** on an open-source repository, but without it users need the advanced flow once enforcement reaches them. Registering keeps "the same install experience they have today". Source: open-source registration guide.
- Most F-Droid builds are signed with F-Droid's key; register that key too (steps in `package-registration.md`). Apps with reproducible builds that ship the developer's signature only need the developer's key.
- F-Droid published an open letter on **2026-02-24** opposing developer verification and advising developers not to sign up, alongside groups such as the EFF and the Free Software Foundation Europe (keepandroidopen.org). This is from search results; f-droid.org was not reachable from this session, and F-Droid's position after February 2026 is **(unverified)**. Present the choice neutrally: registering keeps the normal install path; not registering leaves users with the advanced flow.
- Whether F-Droid itself registers apps on developers' behalf through the Console API is **(unverified)**.

## What to tell users of an unregistered app

- They will see a blocked-install dialog on certified devices (Android 8+) once their country and source are covered.
- They can enable the advanced flow (one-time, 24-hour wait) or install with ADB.
- Updates fail if they later turn the advanced flow off.

## Testing an install on a certified device

1. Use a Google-certified phone or tablet on Android 8+ (Settings > About, or the Play Store's Settings > About > Play Protect certification).
2. Make sure ADB is not how you install: download the APK in the browser or install from the store, as users do.
3. Expect no warning for a registered package and key. A blocked dialog or "unverified developer" warning means the package name or the signing key is not registered (check the key with `cert_fingerprint.py`, then the Status API).
4. Whether a test device outside the enforced countries shows the dialog depends on the rollout in that country **(unverified: Google gives no test switch)**.
