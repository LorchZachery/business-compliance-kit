# FAQ: Android developer verification

Last verified: 2026-12-17. Short answers; details and sources are in the other reference files. Not legal advice.

**What is Android developer verification?**
A Google requirement that apps installed on certified Android devices come from a developer who verified their identity and registered the app's package name and signing key. It started 2026-09-30 in Brazil, Indonesia, Singapore and Thailand (participating stores only) and rolls out globally from January 2027. (`rules-and-timeline.md`)

**Does it affect sideloading?**
Yes, from the 2027 global rollout as it reaches each country: Google says it will cover "all installation sources". Registered apps install normally from anywhere. Unregistered apps need ADB or the advanced flow. In the 2026 phase, sideloads were not checked.

**When is the deadline in my country?**
Brazil, Indonesia, Singapore, Thailand: already enforced for the participating stores since 2026-09-30. Everywhere else: the rollout starts January 2027 with the participating stores and expands by country over several months; Google's distributor guide targets 2027-03-01 for other stores. Google has not published per-country dates. Run `checklist.py --countries XX --as-of YYYY-MM-DD`.

**I only publish on Google Play. Do I need to do anything?**
Usually not. Your Play identity verification counts and Play registered over 99% of Play apps automatically. Open the Android developer verification page in Play Console and register any app marked not registered.

**Android Developer Console vs Play Console?**
Play Console if you publish anything on Google Play (it also registers your outside-Play apps). The Android Developer Console only if you never publish on Play. (`account-types.md`)

**How much does it cost?**
$25 for a full distribution account in the Android Developer Console; free for limited distribution; no new fee for Play developers. Whether the $25 is one-time is unverified.

**I'm a student or hobbyist. Do I need ID?**
No, with a limited distribution account: free, up to 50 invited devices, no government ID.

**How do I register a package name?**
Register package name, add the SHA-256 fingerprint of the signing certificate, and for an existing package name upload an APK signed with that key that contains the console's snippet in `assets/adi-registration.properties`. (`package-registration.md`)

**Which fingerprint do I register if I use Play App Signing?**
For Play installs, Play's app signing key, which Play registers for you. For APKs you ship elsewhere, the key that signs those APKs. An app bundle shows the upload key, which is usually not what users' devices see. (`play-app-signing.md`)

**Someone else uses my package name.**
The key with over 50% of known installs gets priority; with no majority, any key with 50+ installs can register; otherwise first come, first served. Others must pick a new name or request an exception.

**I lost my signing key.**
Google says you cannot register a package without its key. If the app is on Play with Play App Signing, Google holds the app signing key, so Play installs are unaffected.

**Do enterprise apps need it?**
Apps from your organization's managed store on managed devices do not; Google recommends registering anyway for installs outside the managed store.

**Do debug builds need registration?**
Not when installed with ADB or Android Studio. Debug builds shared with testers through another channel do, once enforcement reaches those testers.

**Does Android Studio show the status?**
Yes, Android Studio Panda 4 and later shows it when you generate a signed App Bundle or APK.

**Can I automate it?**
Yes: the Android Developer ID Status API (check) and the Android Developer Console API (register, prove ownership), both usable from CI.

**What about F-Droid?**
Register your key and F-Droid's key (from the APK F-Droid serves) to keep the normal install path. F-Droid opposed the program in a February 2026 open letter. (`sideloading-and-alt-stores.md`)

**Does Google see my app's code or content?**
Google says verification "does not collect information about the app content or functionality".
