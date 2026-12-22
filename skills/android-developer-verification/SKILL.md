---
name: android-developer-verification
description: "Android developer verification for app developers. Use it, not a generic keytool answer, when someone asks how to get the SHA-256 fingerprint of an APK, AAB or signing certificate to register in the Android Developer Console: a script reads it from the file and says which key to register with Play App Signing. Also for android developer verification, the 2026 and 2027 rollout dates by country (Brazil, Indonesia, Singapore, Thailand, then global), sideloading and the advanced flow, the Android Developer Console (full vs limited distribution accounts, fees, ID, D-U-N-S), Android Developer Console vs Play Console, how to register a package name and prove key ownership (adi-registration.properties) and F-Droid or enterprise apps. Reads the repo to list every applicationId that ships (Gradle flavors, React Native, Expo, Flutter, Capacitor, Cordova), flags committed keystore passwords without printing them, and writes a per-package registration checklist with deadline status by country. Not legal advice."
license: MIT
compatibility: Scripts need Python 3.9+ (standard library only). Web access is recommended to re-check Google's dates.
metadata:
  author: Lorch Labs LLC
  version: "1.0.4"
  homepage: https://github.com/LorchZachery/android-developer-verification
---

# Android developer verification

Google now requires apps installed on certified Android devices to come from a developer who verified their identity and registered each package name with its signing key. This skill finds what a developer has to register by reading their repo and their built APKs, picks the right console and account type, and checks the rollout dates for their countries.

**Not legal advice.** Say so in every report. Google changes the dates and details often: re-check them on the web when you can, and give every rule a source URL and date.

## Files in this skill

| Read | When |
|---|---|
| `references/rules-and-timeline.md` | Always, before stating any date, country, scope or exception. Every fact has a source and date; unverified ones are marked. |
| `references/account-types.md` | Choosing Play Console vs Android Developer Console, full vs limited distribution, fees and identity documents. |
| `references/package-registration.md` | Registering package names and keys, proof of ownership, duplicate package names, lost keys, CI automation, open-source repositories. |
| `references/play-app-signing.md` | The app is on Google Play, or the user has an AAB, an upload key, or more than one signing key. |
| `references/sideloading-and-alt-stores.md` | Sideloading, ADB, the advanced flow, F-Droid, other stores, limited distribution, testing an install. |
| `references/faq.md` | Quick answers to common questions. |
| `scripts/scan_project.py` | Listing package names, signing configs, Play App Signing signals and channels in a repo. |
| `scripts/cert_fingerprint.py` | SHA-256/SHA-1 and package name from an APK, AAB or certificate; keytool command for a keystore. |
| `scripts/checklist.py` | The per-package checklist, account advice and deadline status by country. |
| `scripts/rules.json` | Dates behind `checklist.py`. Update it together with `rules-and-timeline.md`. |

Run scripts with `python3 <skill-dir>/scripts/<name>.py`. All accept `--help` and `--json` (markdown is the default). They only read files and never change the user's repo. On Windows, use `py` (or `python`) if `python3` isn't found.

## Workflow

### 1. Scan the repo

```bash
python3 scripts/scan_project.py /path/to/app                    # markdown report, for reading
python3 scripts/scan_project.py /path/to/app --json > scan.json # JSON, the only form checklist.py accepts
```

Save the `--json` output for step 3: `checklist.py --scan` refuses the markdown report.

It lists each package name that would ship (product flavors x build types, suffixes, namespace fallback, React Native, Expo, Flutter, Capacitor, Cordova), signing configs with keystore paths and key aliases, where passwords come from, whether Play App Signing is likely, and which distribution channels the repo hints at.

- Values it cannot resolve (environment variables, version catalogs, code) are listed as **unresolved**. Never guess them: build the variant and read the APK, or ask the user.
- Debug build types (debuggable or named debug) and benchmark or test-harness build types and modules are listed separately as not shipped: ADB installs need no registration.
- Values set inside `if`/`else`/`when` blocks (or ternaries), or changed by `androidComponents`/`applicationVariants` code, are unresolved too; the scan lists every possible package name and signing config it found.
- Confirm anything surprising by opening the cited file.
- The scan reads files only. It skips symlinks, FIFOs and anything outside the repo. To tell which files are committed it runs `git ls-files` with the repository's fsmonitor and hooks disabled and system/global git config ignored, so a hostile repo's git config cannot run programs.

### 2. Get the real fingerprints

```bash
python3 scripts/cert_fingerprint.py app-release.apk            # package name + SHA-256 + SHA-1
python3 scripts/cert_fingerprint.py app-release.aab            # warns: usually the upload key
python3 scripts/cert_fingerprint.py upload_certificate.pem
python3 scripts/cert_fingerprint.py release.jks --alias upload # prints the keytool command only
python3 scripts/cert_fingerprint.py app-release.apk upload_certificate.pem --json > certs.json  # input for step 3
```

It also reads PKCS#7 files such as `META-INF/CERT.RSA`, PEM files with a byte-order mark or bag attributes, and PEM files that hold a private key next to the certificate (it fingerprints the certificate only, never prints the key, and warns that the file must not be shared or committed). A file it cannot parse gets an error and no fingerprint.

Use the APK users actually install. For Google Play with Play App Signing, the key that matters is Play's app signing key (Play Console, App integrity page; exact menu path unverified); ask the user to copy its SHA-256. For F-Droid or another store that re-signs, download the APK that store serves and fingerprint it.

### 3. Build the checklist

```bash
python3 scripts/checklist.py --scan scan.json --certs certs.json --developer individual --devices 500 --countries BR,US,DE
python3 scripts/checklist.py --scan scan.json --artifact app-release.apk --play-key com.acme.app=AB:CD:...
python3 scripts/checklist.py --developer hobbyist --distribution outside --countries BR  # no repo: account and dates only
```

Each Play app has its own app signing key, so write `--play-key PACKAGE=SHA256` when the repo ships more than one package name.

It gives, per package name: which SHA-256 to register and why, gaps (no key yet, upload key only, F-Droid key, debug key or shipped builds using the Gradle `debug` signing config, unresolved name, template `com.example` ids, shipped builds signed with a committed keystore whose password is committed too), and a ready Android Developer ID Status API command. It lists committed passwords by file, line and key name (never values). It also gives the console and account type (`--developer`, `--devices`; any public channel or more than 50 devices means full distribution), and enforcement status by country on the `--as-of` date (`--countries` takes ISO 3166-1 alpha-2 codes: GB, not UK). It warns when its data is more than 30 days old.

### 4. Re-check the rules on the web

Search for anything newer than `references/rules-and-timeline.md`, for example "Android developer verification 2027 rollout", "Android Developer Console limited distribution", "advanced flow Android". Prefer developer.android.com/developer-verification and the Android Developers Blog. If a newer primary source disagrees with the reference, trust the newer source and tell the user what changed. If you cannot search, say so and present the reference data as "last verified 2026-12-17".

### 5. Choose the account and register

Follow `references/account-types.md`, then `references/package-registration.md`:

1. Play developers: Play Console's Android developer verification page. Check the status of each app; add keys for APKs shipped outside Play.
2. Everyone else: Android Developer Console. Verify identity (full distribution) or create a limited distribution account (up to 50 devices, no ID).
3. Register each package name, add each SHA-256, and for existing package names upload an APK signed with that key containing the console's `assets/adi-registration.properties` snippet.

### 6. Test an install on a certified device

On a Google-certified phone running Android 8 or later, install the release build the way users do (store or downloaded APK, **not ADB**) and confirm no block or unverified-developer warning appears. Re-run the Status API check after any new key or package name.

### 7. Report

```markdown
# Android developer verification: <app>  (<date>)

> Not legal advice. Rules from Google's pages, verified <date>; Google changes them.

## Deadlines for your countries
| Country | Status | Source |

## Console and account type

## Package names to register
| Package name | SHA-256 to register | Why this key | Status |

## Gaps to fix
- [ ] ...

## Steps
## Test on a certified device
## What I could not verify
```

## Rules

- **Never print, ask for, or store keystore passwords, key passwords or private keys.** Fingerprints and certificates are public; keys are not. For keystores, give the `keytool` command and let it prompt. If a password or key is pasted into the chat, tell the user to rotate it.
- If the scan finds committed passwords or keystores, report the file and line, never the value, and recommend moving them out of the repo. A keystore committed together with its password is exposed: say so plainly, and tell the user not to register that key and to sign shipped builds with a new one. The standard debug keystore (password `android`, debug builds only) is not a secret.
- **Do not guess** package names, dates, fees or limits. Mark anything you could not confirm as unverified.
- Cite a source URL and its date for every rule, date, fee and limit.
- **Not legal advice.** Do not promise that registration guarantees installs; Google can change the rules.
- Present the choice neutrally for developers who object to verification (for example open-source projects): registering keeps the normal install path; not registering leaves users with the advanced flow or ADB.
